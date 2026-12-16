import {readFileSync} from 'node:fs'
import {stripTypeScriptTypes} from 'node:module'
import assert from 'node:assert/strict'
const code = readFileSync(new URL('../src/features/storage/directUpload.ts', import.meta.url), 'utf8')
const mocked = code.replace(/^import .* from "\.\/api"/m,
  'const storageApi=globalThis.mockApi; class StorageRequestError extends Error {}')

const file = new File(['12345'],'resume.bin')
const parts=[]
let paused=false,completed=false
globalThis.mockApi = async (path,options) => {
  if(path.endsWith('/parts')) return {parts:[],received:0,size:file.size}
  if(path.endsWith('/presign')) {
    const {number}=JSON.parse(options.body)
    parts.push(number)
    assert(number<=5, 'Requested a part outside the file')
    return {size:1,url:'https://example.invalid/'+number,headers:{}}
  }
  if(path.endsWith('/confirm')) return {received:file.size}
  if(path.endsWith('/complete')) {completed=true;return}
  throw Error(path)
}
globalThis.fetch = async () => {
  if(!paused && parts.length===1){
    paused=true
    setTimeout(()=>{paused=false},100)
  }
  return {ok:true}
}
const {directUpload} = await import('data:text/javascript;base64,'+Buffer.from(stripTypeScriptTypes(mocked)).toString('base64'))
await directUpload('/api/uploads',file,{id:'test',key:'',received:0,chunk_size:1,direct_part_size:1},
  new AbortController().signal,()=>{},()=>paused)
assert.deepEqual(parts.sort(),[1,2,3,4,5])
assert(completed)
console.log('Resumed five parts with four workers')
