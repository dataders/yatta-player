const fs=require('fs'),z=require('zlib')
const bmp=fs.readFileSync('source.bmp')
if(bmp.readInt32LE(18)!==1000||bmp.readInt32LE(22)!==-1000||bmp.readUInt16LE(28)!==24||bmp.readUInt32LE(10)!==54)throw Error('Expected a 1000px top-down RGB BMP')
for(let dpi of [203,300]){
 const n=Math.round(48*dpi/25.4),w=n+1,area=new Float64Array(w*w),pixels=new Float64Array(n*n)
 for(let y=0;y<n;y++)for(let x=0;x<n;x++){
 let l=0,c=0
 for(let j=Math.round(y*1000/n);j<Math.round((y+1)*1000/n);j++)for(let i=Math.round(x*1000/n);i<Math.round((x+1)*1000/n);i++){
 const o=54+(j*1000+i)*3
 l+=bmp[o]*.15+bmp[o+1]*.55+bmp[o+2]*.3;c++}
 const v=Math.pow(l/(c*255),Number(process.argv[2]||0.8))
 pixels[y*n+x]=v;area[(y+1)*w+x+1]=v+area[y*w+x+1]+area[(y+1)*w+x]-area[y*w+x]
 }
 let dots=new Float64Array(n*n)
 function mean(x,y,r){
 const a=Math.max(0,x-r),b=Math.min(n,x+r+1),c=Math.max(0,y-r),d=Math.min(n,y+r+1)
 return (area[d*w+b]+area[c*w+a]-area[d*w+a]-area[c*w+b])/((b-a)*(d-c))
 }
 for(let y=0;y<n;y++)for(let x=0;x<n;x++){
 const i=y*n+x,v=pixels[i]
 dots[i]=Math.min(1,Math.max(0, .11+.94*v+.84*(v-mean(x,y,Math.round(n/32)))+.6*(v-mean(x,y,2))))

 }
 const stride=1+Math.ceil(n/8),out=Buffer.alloc(n*stride)
 for(let y=0;y<n;y++)for(let k=0;k<n;k++){
 const dir=y%2?-1:1,x=dir===1?k:n-1-k,i=y*n+x,bit=+(dots[i]>=.5),err=(dots[i]-bit)/16
 if(bit)out[y*stride+1+(x>>3)]|=128>>(x%8)
 if(k<n-1)dots[i+dir]+=err*7
 if(k>0)dots[i+n-dir]+=err*3
 dots[i+n]+=err*5
 if(k<n-1)dots[i+n+dir]+=err
 }
 function u(i){let b=Buffer.alloc(4);b.writeUInt32BE(i);return b}
 function chunk(name,b){let a=Buffer.concat([Buffer.from(name),b]);return Buffer.concat([u(b.length),a,u(z.crc32(a))])}
 fs.writeFileSync(dpi+'.png',Buffer.concat([Buffer.from('89504e470d0a1a0a','hex'),chunk('IHDR',Buffer.concat([u(n),u(n),Buffer.from([1,0,0,0,0])])),chunk('IDAT',z.deflateSync(out)),chunk('IEND',Buffer.alloc(0))]))
}
