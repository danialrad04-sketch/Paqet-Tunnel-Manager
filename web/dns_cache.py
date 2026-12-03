"""Bounded DNS response cache with coalescing and short-lived stale answers."""
import asyncio
from collections import Counter, OrderedDict
from dataclasses import dataclass
import logging

import dns.exception
import dns.flags
import dns.message
import dns.rcode
import dns.rdatatype


STALE_WINDOW = 120
STALE_WAIT = 1.0
STALE_TYPES = {dns.rdatatype.A, dns.rdatatype.AAAA, dns.rdatatype.CNAME}


@dataclass
class Reply:
    wire: bytes
    stored: float
    expires: float
    stale_until: float
    negative: bool
    hits: int = 0
    retry_after: float = 0

    def message(self, query, now, stale=False):
        result = from_wire(self.wire, query)
        if stale:
            result.flags &= ~dns.flags.AD
        age = int(now - self.stored)
        for rrset in (*result.answer, *result.authority, *result.additional):
            ttl = max(0, rrset.ttl - age)
            if self.negative:
                ttl = min(ttl, max(0, int(self.expires - now)))
            rrset.ttl = min(30, max(1, int(self.stale_until - now)), ttl or 30) if stale else ttl
        return result


def from_wire(packet, query):
    result = dns.message.from_wire(packet)
    result.id = query.id
    result.question = query.question
    return result


class ResolverCache:
    def __init__(self, clock, capacity=4096, max_bytes=8 * 1024 * 1024):
        self.clock = clock
        self.capacity = capacity
        self.max_bytes = max_bytes
        self.entries = OrderedDict()
        self.inflight = {}
        self.tasks = set()
        self.metrics = Counter()
        self.size = 0
        self.generation = 0

    def clear(self):
        self.entries.clear()
        self.inflight.clear()
        self.size = 0
        self.generation += 1

    def view(self):
        return {key: self.metrics[key] for key in ("hit", "negative_hit", "miss", "shared", "prefetch", "stale", "overload", "evicted")} | {
            "entries": len(self.entries), "capacity": self.capacity, "bytes": self.size, "pending": len(self.tasks)}

    def remove(self, key):
        previous = self.entries.pop(key, None)
        if previous:
            self.size -= len(previous.wire)

    def remember(self, key, query, result, packet):
        if result.flags & dns.flags.TC or len(packet) > min(self.max_bytes, 8192):
            return
        question = query.question[0]
        negative = result.rcode() == dns.rcode.NXDOMAIN or (result.rcode() == dns.rcode.NOERROR and
                    not any(item.rdtype == question.rdtype for item in result.answer))
        ttls = [item.ttl for item in (*result.answer, *result.authority, *result.additional)]
        if negative:
            soas = [min(group.ttl, item.minimum) for group in result.authority if group.rdtype == dns.rdatatype.SOA for item in group]
            if not soas:
                return
            ttls.extend(soas)
        elif result.rcode() != dns.rcode.NOERROR or not result.answer:
            return
        ttl = min(min(ttls), 120 if negative else 900)
        if ttl <= 0:
            return
        stale = (not negative and question.rdtype in STALE_TYPES and not query.ednsflags & dns.flags.DO
                 and not query.flags & dns.flags.CD)
        now = self.clock()
        self.entries[key] = Reply(packet, now, now + ttl, now + ttl + (STALE_WINDOW if stale else 0), negative)
        self.size += len(packet)
        while len(self.entries) > self.capacity or self.size > self.max_bytes:
            _, oldest = self.entries.popitem(last=False)
            self.size -= len(oldest.wire)
            self.metrics["evicted"] += 1

    def refresh(self, key, query, resolve):
        existing = self.inflight.get(key)
        if existing:
            return existing, False
        generation = self.generation

        async def run():
            try:
                result = await resolve()
                if result is None or result.rcode() in (dns.rcode.SERVFAIL, dns.rcode.REFUSED):
                    previous = self.entries.get(key)
                    if generation == self.generation and previous:
                        previous.retry_after = self.clock() + 2
                    return None
                packet = result.to_wire(max_size=65535)
                if generation == self.generation:
                    # Authoritative changes (including uncachable answers) retire the old entry.
                    self.remove(key)
                    self.remember(key, query, result, packet)
                return packet
            except dns.exception.DNSException:
                return None
            finally:
                if self.inflight.get(key) is asyncio.current_task():
                    self.inflight.pop(key)

        task = asyncio.create_task(run())
        self.inflight[key] = task
        self.tasks.add(task)

        def finish(done):
            self.tasks.discard(done)
            if not done.cancelled() and (error := done.exception()) is not None:
                logging.warning("Gaming DNS cache refresh failed: %s", type(error).__name__)

        task.add_done_callback(finish)
        return task, True

    async def resolve(self, scope, query, resolve, *, use_cache=True, allow_stale=True):
        if not use_cache or query.options:
            return await resolve()
        question = query.question[0]
        key = (scope, question.name, question.rdclass, question.rdtype, query.flags, query.edns, query.ednsflags, query.payload)
        item = self.entries.get(key)
        now = self.clock()
        if item and now < item.expires:
            self.entries.move_to_end(key)
            self.metrics["negative_hit" if item.negative else "hit"] += 1
            item.hits += 1
            lifetime = item.expires - item.stored
            if now >= item.retry_after and item.hits >= 3 and lifetime >= 15 and (item.expires - now) <= max(2, lifetime * .10):
                if key not in self.inflight and len(self.tasks) < 128:
                    self.metrics["prefetch"] += 1
                    self.refresh(key, query, resolve)
            return item.message(query, now)
        overloaded = len(self.tasks) >= 128 and key not in self.inflight
        if overloaded:
            self.metrics["overload"] += 1
        if allow_stale and item and now < item.stale_until and (overloaded or now < item.retry_after):
            self.metrics["stale"] += 1
            return item.message(query, now, stale=True)
        if overloaded:
            return None
        task, created = self.refresh(key, query, resolve)
        self.metrics["miss" if created else "shared"] += 1
        if allow_stale and item and now < item.stale_until:
            try:
                packet = await asyncio.wait_for(asyncio.shield(task), STALE_WAIT)
            except asyncio.TimeoutError:
                packet = None
            if not packet and self.entries.get(key) is item and self.clock() < item.stale_until:
                self.metrics["stale"] += 1
                return item.message(query, self.clock(), stale=True)
        else:
            if item:
                self.remove(key)
            packet = await asyncio.shield(task)
        return from_wire(packet, query) if packet else None
