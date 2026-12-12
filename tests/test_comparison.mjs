import test from "node:test";
import assert from "node:assert/strict";
import {parseCapture, overlap, summarize} from "../web/static/comparison.js";

function sample(utc, drops = 0, NRestarts = 0) {
  return {utc, unit:{NRestarts}, interface:{rx_dropped:drops, tx_dropped:0, rx_errors:0, tx_errors:0}};
}
function report(start = 100) {
  return {format:"paqet-diagnostic-v2", capture:{started:start, ended:start+30,
    samples:[sample(start),sample(start+5)], markers:[start,start+10,start+30]}};
}

test("only shared times and distinct markers are selectable", () => {
  assert.deepEqual(overlap(parseCapture(report()), parseCapture(report(110))),
    {start:110, end:130, markers:[110,120,130]});
});
test("reject duplicates, separated periods and mixed demo data", () => {
  const a = parseCapture(report());
  for (const other of [report(), report(130), {...report(),demo:true}])
    assert.throws(() => overlap(a,parseCapture(other)));
});
test("reject unfinished, unordered or unknown input", () => {
  const a = report();
  assert.throws(() => parseCapture({...a,journal_events:[{utc:101,count:1,category:"__proto__"}]}));
  assert.throws(() => parseCapture({...a,format:"legacy"}));
  assert.throws(() => parseCapture({...a,capture:{...a.capture,active:true}}));
  a.capture.samples.reverse();
  assert.throws(() => parseCapture(a));
});
test("exclude discontinuities and missing counters", () => {
  const a = report();
  a.capture.samples = [sample(100,9),sample(105,1),sample(120,12),sample(125,14,1),{utc:130,error:"failed"}];
  const s = summarize(parseCapture(a),100,130);
  assert.deepEqual([s.gaps,s.resets,s.interfaces,s.drops,s.failed,s.restarts],[1,1,1,2,1,1]);
  assert.equal(s.log,null);
});
test("export only aggregates within chosen time", () => {
  const a = report();
  a.capture.samples[0].secret = "private";
  a.journal_events = [100,103,109].map(utc => ({utc,category:"timeout",count:2,text:"private"}));
  const result = summarize(parseCapture(a),100,105);
  assert.deepEqual(result.log,{timeout:4});
  assert.ok(!JSON.stringify(result).includes("private"));
});
