"""DNS cache behavior independent of wall-clock delays and real upstreams."""
import asyncio
import unittest

from test_gaming_dns import gaming

if gaming:
    import dns.flags
    import dns.message
    import dns.rcode
    import dns.rrset


@unittest.skipUnless(gaming, "dnspython is required")
class ResolverCacheTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.now = 100.0
        self.cache = gaming.ResolverCache(lambda: self.now)

    @staticmethod
    def reply(query, ttl=30):
        result = dns.message.make_response(query)
        result.flags |= dns.flags.AD
        result.answer.append(dns.rrset.from_text(query.question[0].name, ttl, "IN", "A", "9.9.9.9"))
        return result

    async def test_parallel_requests_share_upstream_and_get_their_own_ids(self):
        query = dns.message.make_query("example.org", "A")
        query.id = 100
        queries = [dns.message.make_query("EXAMPLE.org", "A") for _ in range(20)]
        for number, item in enumerate(queries, 1):
            item.id = number
        calls = 0
        ready = asyncio.Event()

        async def upstream():
            nonlocal calls
            calls += 1
            await ready.wait()
            return self.reply(query)

        pending = [asyncio.create_task(self.cache.resolve("provider", item, upstream)) for item in queries]
        await asyncio.sleep(0)
        ready.set()
        results = await asyncio.gather(*pending)
        self.assertEqual(calls, 1)
        self.assertEqual([result.id for result in results], [item.id for item in queries])
        self.assertEqual(self.cache.view()["shared"], len(queries) - 1)

    async def test_stale_is_short_lived_and_negative_answers_expire(self):
        query = dns.message.make_query("example.org", "A")

        async def upstream():
            return self.reply(query)

        async def offline():
            return None

        await self.cache.resolve("provider", query, upstream)
        self.now += 35
        answer = await self.cache.resolve("provider", query, offline)
        self.assertEqual(answer.answer[0].ttl, 30)
        self.assertFalse(answer.flags & dns.flags.AD)
        self.now += 120
        self.assertIsNone(await self.cache.resolve("provider", query, offline))

        async def negative():
            result = dns.message.make_response(query)
            result.set_rcode(dns.rcode.NXDOMAIN)
            result.authority.append(dns.rrset.from_text("example.org.", 600, "IN", "SOA",
                                                        "ns.example.org. hostmaster.example.org. 1 60 60 60 5"))
            return result

        await self.cache.resolve("provider", query, negative)
        self.now += 2
        self.assertEqual((await self.cache.resolve("provider", query, offline)).authority[0].ttl, 3)
        self.now += 3
        self.assertIsNone(await self.cache.resolve("provider", query, offline))

    async def test_prefetch_and_clear_prevent_old_work_refilling_cache(self):
        query = dns.message.make_query("example.org", "A")
        blocked = asyncio.Event()
        calls = 0

        async def upstream():
            nonlocal calls
            calls += 1
            if calls == 2:
                await blocked.wait()
            return self.reply(query)

        await self.cache.resolve("provider", query, upstream)
        self.now += 28
        for _ in range(3):
            self.assertEqual((await self.cache.resolve("provider", query, upstream)).answer[0].ttl, 2)
        await asyncio.sleep(0)
        self.assertEqual(self.cache.view()["prefetch"], 1)
        self.assertEqual(calls, 2)
        self.cache.clear()
        blocked.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(self.cache.view()["entries"], 0)
        self.assertEqual(self.cache.view()["pending"], 0)

    async def test_stale_throttles_refresh_and_protected_mode_expires(self):
        query = dns.message.make_query("example.org", "A")
        calls = 0

        async def upstream():
            nonlocal calls
            calls += 1
            if calls == 1:
                return self.reply(query, ttl=3)
            return None

        await self.cache.resolve("provider", query, upstream)
        self.now += 4
        for _ in range(10):
            answer = await self.cache.resolve("provider", query, upstream)
            self.assertFalse(answer.flags & dns.flags.AD)
        self.assertEqual(calls, 2)
        self.assertEqual(self.cache.view()["stale"], 10)
        self.assertIsNone(await self.cache.resolve("provider", query, upstream, allow_stale=False))
