import asyncio,json,os,pathlib
import websockets
from nostr_sdk import Keys,SecretKey,Event,UnwrappedGift
root=pathlib.Path.home()/"workspace/muse-relay-live"
inbox=root/"inbox.jsonl"; seen_file=root/"seen.json"
seen=set(json.loads(seen_file.read_text())) if seen_file.exists() else set()
secret=[l.split()[1] for l in open(pathlib.Path.home()/"workspace/muse-relay-keys/eido-nostr.txt") if l.startswith('secret_key_hex')][0]
keys=Keys(SecretKey.parse(secret))
async def main():
 proxy=os.environ.get('https_proxy') or os.environ.get('HTTPS_PROXY')
 while True:
  try:
   async with websockets.connect('wss://nos.lol',proxy=proxy,open_timeout=15) as ws:
    await ws.send(json.dumps(['REQ','muse-relay',{'kinds':[1059],'#p':[keys.public_key().to_hex()],'limit':20}]))
    async for raw in ws:
     msg=json.loads(raw)
     if msg[0]!='EVENT': continue
     eid=msg[2]['id']
     if eid in seen: continue
     seen.add(eid); seen_file.write_text(json.dumps(sorted(seen)))
     try:
      gift=UnwrappedGift.from_gift_wrap(keys,Event.from_json(json.dumps(msg[2])))
      rec={'id':eid,'from':gift.sender().to_hex(),'body':gift.rumor().content()}
      with open(inbox,'a') as f: f.write(json.dumps(rec)+'\n')
      print(json.dumps(rec),flush=True)
     except Exception as e: print('decrypt failed',repr(e),flush=True)
  except Exception as e:
   print('reconnect',repr(e),flush=True); await asyncio.sleep(5)
asyncio.run(main())
