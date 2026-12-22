import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const source = readFileSync("_worker.js", "utf8");
const start = source.indexOf("function 创建MuxCool管理器(");
const end = source.indexOf("\nfunction 解析魏烈思请求(", start);
assert.ok(start >= 0 && end > start);
const context = {
  Uint8Array, ArrayBuffer, Map, Promise, TextDecoder, setTimeout, clearTimeout,
  数据转Uint8Array(v) { return v instanceof Uint8Array ? v : v instanceof ArrayBuffer ? new Uint8Array(v) : new Uint8Array(v); },
  拼接字节数据(...parts) { const out = new Uint8Array(parts.reduce((n,p)=>n+p.byteLength,0)); let o=0; for(const p of parts){out.set(p,o);o+=p.byteLength;} return out; }
};
const create = vm.runInNewContext(source.slice(start,end) + "\n创建MuxCool管理器", context);

function newFrame(id, host, port=443, payload=new Uint8Array()) {
  const d = new TextEncoder().encode(host);
  const m = new Uint8Array([id>>8,id&255,1,payload.length?1:0,1,port>>8,port&255,2,d.length,...d]);
  const out = new Uint8Array(2+m.length+(payload.length?2+payload.length:0));
  out[0]=m.length>>8; out[1]=m.length; out.set(m,2);
  if(payload.length){out[2+m.length]=payload.length>>8;out[3+m.length]=payload.length;out.set(payload,4+m.length);}
  return out;
}
function dataFrame(id,p) {
  const m=new Uint8Array([id>>8,id&255,2,1]), out=new Uint8Array(8+p.length);
  out[1]=4;out.set(m,2);out[6]=p.length>>8;out[7]=p.length;out.set(p,8);return out;
}
function endFrame(id){return new Uint8Array([0,4,id>>8,id&255,3,0]);}
const tick=()=>new Promise(r=>setTimeout(r,5));
function socket(host,writes,gate=null){
  let ctl;
  return {host,readable:new ReadableStream({start(c){ctl=c;}}),
    writable:new WritableStream({write(v){return gate?gate.then(()=>writes.push(...v)):writes.push(...v);}}),
    close(){try{ctl.close();}catch{}}};
}
function manager(open,send=async()=>{}){return create({打开TCP:open,发送载荷:send});}

test("fragmented frames and TCP target parsing",async()=>{
  const targets=[];
  const m=manager(async(host,port)=>{targets.push({host,port});return socket(host,[]);});
  const f=newFrame(7,"example.org",443,new Uint8Array([1,2,3]));
  m.feed(f.subarray(0,3));assert.equal(m.stats().sessions,0);
  m.feed(f.subarray(3));await tick();
  assert.deepEqual(targets,[{host:"example.org",port:443}]);
  assert.equal(m.stats().sessions,1);await m.close();
});
test("parallel sessions stay isolated, FIFO is preserved, and End closes only one",async()=>{
  const sockets=new Map(),out=[];
  const m=manager(async host=>{const writes=[],s=socket(host,writes);sockets.set(host,{s,writes});return s;},async f=>out.push(Array.from(f)));
  m.feed(newFrame(1,"one.test"));m.feed(newFrame(2,"two.test"));await tick();
  m.feed(dataFrame(1,new Uint8Array([11])));m.feed(dataFrame(1,new Uint8Array([12])));m.feed(dataFrame(2,new Uint8Array([21])));await tick();
  assert.deepEqual(sockets.get("one.test").writes,[11,12]);assert.deepEqual(sockets.get("two.test").writes,[21]);
  m.feed(endFrame(1));await tick();assert.equal(m.stats().sessions,1);
  m.feed(dataFrame(2,new Uint8Array([22])));await tick();assert.deepEqual(sockets.get("two.test").writes,[21,22]);await m.close();
});
test("a stalled writer in one session does not block another",async()=>{
  let release;const gate=new Promise(r=>release=r),writes=new Map();
  const m=manager(async host=>{const out=[];writes.set(host,out);return socket(host,out,host==="slow.test"?gate:null);});
  m.feed(newFrame(10,"slow.test"));m.feed(newFrame(11,"fast.test"));await tick();
  m.feed(dataFrame(10,new Uint8Array([1])));m.feed(dataFrame(11,new Uint8Array([2])));await tick();
  assert.deepEqual(writes.get("fast.test"),[2]);assert.deepEqual(writes.get("slow.test"),[]);
  release();await tick();assert.deepEqual(writes.get("slow.test"),[1]);await m.close();
});
test("rejects malformed metadata and non-TCP New frames",async()=>{
  const bad=manager(async()=>{throw Error("unused");});
  assert.throws(()=>bad.feed(new Uint8Array([0,3,0,1,1])),/metadata length/);
  const tcpOnly=manager(async()=>{throw Error("must reject before dial");});
  const f=newFrame(1,"dns.test",53);f[6]=2;
  tcpOnly.feed(f); assert.equal(tcpOnly.stats().sessions,0);
  tcpOnly.feed(newFrame(2,"valid.test")); await tick(); assert.equal(tcpOnly.stats().sessions,1); await tcpOnly.close();
});
test("enforces the per-carrier session cap",async()=>{
  const m=manager(async host=>socket(host,[]));
  for(let id=1;id<=16;id++)m.feed(newFrame(id,"h"+id+".test"));
  m.feed(newFrame(17,"overflow.test"));
  assert.equal(m.stats().sessions,16);
  await m.close();
});
