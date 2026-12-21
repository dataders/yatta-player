const fs=require('fs'),z=require('zlib')
const colors={'.':'000000',w:'fff9df',y:'ffe448',g:'ffa023',o:'ff631e',r:'e9253c',d:'a01937',p:'ff83cf',v:'aa67ff',m:'6536b3',b:'3779ef',c:'60e6ff',t:'10b498',l:'aaff48',s:'9ca8cc',a:'596084',h:'ad5c30',k:'663329'}
function num(n){let b=Buffer.alloc(4);b.writeUInt32BE(n);return b}
function chunk(name,data){let buf=Buffer.concat([Buffer.from(name),data]);return Buffer.concat([num(data.length),buf,num(z.crc32(buf))])}
function png(file,w,h,pixel){
 let rows=[]
 for(let y=0;y<h;y++){let row='00';for(let x=0;x<w;x++)row+=pixel(x,y)+'ff';rows.push(Buffer.from(row,'hex'))}
 fs.writeFileSync(file,Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',Buffer.concat([num(w),num(h),Buffer.from([8,6,0,0,0])])),chunk('IDAT',z.deflateSync(Buffer.concat(rows))),chunk('IEND',Buffer.alloc(0))]))
}
const plan=JSON.parse(fs.readFileSync('plan.json','utf8'))
const art=fs.readFileSync('art.txt','utf8').trim().split(/\r?\n/)
const count=plan.tracks.filter(t=>t.number).length
if(art.length!==plan.tracks.length)throw Error('Supply one icon per track including credits')
const icons=art.map((a,i)=>{
 const rows=a.toLowerCase().replaceAll(' ','').split('/'),width=Math.max(...rows.map(r=>r.length))
 if(!rows.some(r=>/[^.]/.test(r))||rows.some(r=>[...r].some(c=>!colors[c]))||rows.length>14||width>16)throw Error(a)
 const dx=Math.floor((16-width)/2),dy=2+Math.floor((14-rows.length)/2)
 const pixel=(x,y)=>{
   if(x<0||x>=16||y<0||y>=16)return '000000'
   const chapter=plan.tracks[i].number
   if(y===0&&chapter){
    const pos=count===1?16:16*(chapter-1)/(count-1)
    if(x<Math.floor(pos))return 'ffb521'
    if(x===Math.floor(pos))return pos%1>=.5?'fff19b':'ffffff'
    return '182450'
   }
   return colors[rows[y-dy]?.[x-dx]||'.']
 }
 png('icons/'+(i+1)+'.png',16,16,pixel)
 return pixel
})
let cols=Math.min(8,Math.ceil(Math.sqrt(art.length)))
png('preview.png',cols*100,Math.ceil(art.length/cols)*100,(x,y)=>icons[Math.floor(y/100)*cols+Math.floor(x/100)]?.(Math.floor((x%100-10)/5),Math.floor((y%100-10)/5))||'000000')
