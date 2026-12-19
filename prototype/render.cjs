// Render template projects offline. Only runs the bundled drawing code.
const fs=require('node:fs'),{createCanvas}=require('@napi-rs/canvas'),{once}=require('events');
const html=fs.readFileSync(__dirname+'/Astra.html','utf8'),src=html.split('<script>')[1].split('</script>')[0];
new Function(src);
const {paint,shot}=new Function('const '+src.slice(src.indexOf('names='),src.indexOf('function show'))+';return {paint,shot}')();
const shots=process.argv[2]?JSON.parse(fs.readFileSync(process.argv[2],'utf8')):html.split('id=scriptText>')[1].split('</textarea>')[0].split('\n').map(shot);
if(!process.argv[2]){
shots[0].title="";
require('assert').deepStrictEqual(shots.map(s=>s.k),[4]);
require('assert').strictEqual(shot('ocean').k,3);
}
const c=createCanvas(1280,720),g=c.getContext('2d');
async function render(){
for(const {title,d,k} of shots){
if(!Number.isInteger(d)||d<1||d>12||![0,1,2,3,4].includes(k))throw Error('Invalid scene');
for(let f=0;f<24*d;f++){
paint(g,{title,d,k},f/24);
if(!process.stdout.write(c.toBuffer('image/png')))await once(process.stdout,'drain');
}
}}
render().catch(e=>{console.error(e);process.exitCode=1})
