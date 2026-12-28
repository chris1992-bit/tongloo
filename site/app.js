const loop = document.querySelector('#loop')
const canvas = loop.querySelector('canvas')
const shadow = document.querySelector('.shadow')
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
const low = navigator.hardwareConcurrency <= 2 || navigator.connection?.saveData
function sculpture() {
  const gl = canvas.getContext('webgl', { antialias: !low, alpha: true })
  if (!gl) return
  const program = gl.createProgram()
  function shader(type, code) {
    const s = gl.createShader(type)
    gl.shaderSource(s, code)
    gl.compileShader(s)
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s))
    gl.attachShader(program,s)
  }
  shader(gl.VERTEX_SHADER, `
    attribute vec3 param;
    uniform vec3 pose;
    varying vec3 N,P,Q;
    mat2 turn(float a){return mat2(cos(a),sin(a),-sin(a),cos(a));}
    vec3 path(float t,float side){
      return vec3(.72*side+cos(t),sin(t)*.78,side*.63*sin(t));
    }
    void main(){
      float t=param.x, a=param.y, side=param.z;
      vec3 p=path(t,side);
      vec3 tangent=normalize(path(t+.002,side)-path(t-.002,side));
      vec3 U=normalize(cross(tangent,vec3(0.,0.,1.)));
      vec3 V=cross(U,tangent);
      float b=a;
      vec3 normal=U*cos(b)+V*sin(b);
      p+=normal*(.316+.028*cos(3.*a+2.*t));
      p.xy*=vec2(1.+pose.z*.06,1.-pose.z*.09);
      mat2 x=turn(pose.y+.12), y=turn(pose.x-.13),z=turn(.24+pose.x*.25);
      p.yz=x*p.yz;p.xz=y*p.xz;p.xy=z*p.xy;
      normal.yz=x*normal.yz;normal.xz=y*normal.xz;normal.xy=z*normal.xy;
      N=normal;P=p;Q=param;
      gl_Position=vec4(p.x*.358,p.y*.637,-p.z*.21,1.-.094*p.z);
    }`)
  shader(gl.FRAGMENT_SHADER, `
    precision highp float;
    varying vec3 N,P,Q;
    float strip(float x,float center,float w){return 1.-smoothstep(0.,w,abs(x-center));}
    void main(){
      vec3 v=normalize(vec3(0.,0.,10.6)-P);
      vec3 n=normalize(N);
      float line=Q.y*36.+Q.x*3.;
      float rib=sin(line);
      n=normalize(n+.022*rib*vec3(n.y,-n.x,n.x));
      vec3 r=reflect(-v,n);
      float f=1.-abs(dot(n,v));
      float h=r.y+.34*r.x-.23*r.z;
      float warm=step(0.,Q.z);
      vec3 pigment=mix(vec3(.94,.145,.012),vec3(.21,.25,.29),warm);
      vec3 light=mix(vec3(1.,.52,.055),vec3(.91,.96,.99),warm);
      float caustic=.48+.38*sin(7.*Q.y+2.*sin(Q.x*3.))+.12*rib;
      vec3 c=mix(pigment*.48,light,clamp(caustic,0.,1.));
      c=mix(c,pigment,.26)+.13*strip(h,-.4,.36);
      c*=.48+.52*smoothstep(-.38,.38,h)+.23*strip(h,-.82,.17);
      c*=1.-.82*strip(h,.28,.125);
      c=mix(c,light,strip(f,.54,.16)*.7);
      c+=.5*strip(h,.78,.34)+.8*strip(h,.66,.055)+.72*strip(h,-.74,.046);
      c+=.83*strip(r.x+.3*r.z,-.55,.07)*smoothstep(-.65,.7,h);
      c+=.6*strip(f,.84,.04)+.13*pow(abs(rib),8.);
      c*=.64+.36*smoothstep(-1.,.16,P.z+.18*abs(P.x));
      c=mix(c,vec3(.96),pow(f,6.));
      gl_FragColor=vec4(c,1.);
    }`)
  gl.linkProgram(program)
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) throw Error('shader')
  gl.useProgram(program)
  gl.enable(gl.DEPTH_TEST)
  const vertices=[], indices=[]
  const rows=low?96:192, cols=low?48:96
  for(const side of [-1,1]) {
    for(let i=0;i<=rows;i++) for(let j=0;j<=cols;j++) {
      const k=vertices.length/3, m=k+cols+1
      vertices.push(i*2*Math.PI/rows,j*2*Math.PI/cols,side)
      if(i<rows && j<cols) indices.push(k,k+1,m,m,k+1,m+1)
    }
  }
  function buffer(type,data) {
    gl.bindBuffer(type,gl.createBuffer())
    gl.bufferData(type,data,gl.STATIC_DRAW)
  }
  buffer(gl.ARRAY_BUFFER,new Float32Array(vertices))
  buffer(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(indices))
  const attr=gl.getAttribLocation(program,'param')
  gl.enableVertexAttribArray(attr)
  gl.vertexAttribPointer(attr,3,gl.FLOAT,false,0,0)
  const pose=gl.getUniformLocation(program,'pose')
  return (x,y,lift)=>{
    gl.viewport(0,0,canvas.width,canvas.height)
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
    gl.uniform3f(pose,x,y,lift)
    gl.drawElements(gl.TRIANGLES,indices.length,gl.UNSIGNED_SHORT,0)
    loop.classList.add('ready')
  }
}

let render
try { render=sculpture() } catch { render=null }
let frame=0, last=0
const current=[0,0,0], speed=[0,0,0], goal=[0,0,0]
function paint(time) {
  frame=0
  const dt=Math.min(1.6,(time-last)/16.67)
  last=time
  let moving=false
  for(let i=0;i<3;i++){
    const delta=goal[i]-current[i]
    speed[i]=(speed[i]+delta*.155*dt)*Math.pow(.57,dt)
    current[i]+=speed[i]*dt
    if(Math.abs(delta)+Math.abs(speed[i])>.001) moving=true
    else {current[i]=goal[i];speed[i]=0}
  }
  const [x,y,lift]=current
  if(!low || !moving) render?.(x*.56,y*.42,lift)
  canvas.style.transform=`translate(${x*10}%,${y*12-lift*4}%) scale(${1+lift*.075})`
  shadow.style.transform=`translateX(${x*10}%) scale(${1-lift*.32})`
  shadow.style.opacity=1-lift*.65
  if(moving) frame=requestAnimationFrame(paint)
}
function aim(x=0,y=0,lift=0){
  goal.splice(0,3,...(reduced.matches?[0,0,0]:[x,y,lift]))
  if(!frame) frame=requestAnimationFrame(paint)
}
new ResizeObserver(()=>{
  canvas.width=Math.min(low?580:1480,canvas.clientWidth*Math.min(devicePixelRatio,2))
  canvas.height=Math.round(canvas.width/1.78)
  aim()
}).observe(loop)
canvas.onwebglcontextlost=()=>{render=null;loop.classList.remove('ready')}
const primary=document.querySelector('.primary')
const hint=document.querySelector('#hint')
const statusLine=document.querySelector('#step')
const text=document.querySelector('#prompt').textContent
const coarse=matchMedia('(pointer:coarse)')
const shareable=!!navigator.share && (!navigator.canShare || navigator.canShare({text}))
function instruction(){
  hint.textContent=coarse.matches
    ? shareable?'上推双环，选择分享对象':'轻点双环，复制后粘贴给助手'
    :'把双环拖进助手的输入框'
}
instruction()
coarse.addEventListener('change',instruction)
let start=null, dragging=false, suppress=false
const clamp=v=>Math.max(-1,Math.min(1,v))
function rest(){
  start=null
  dragging=false
  aim()
  instruction()
  loop.draggable=true
}
loop.addEventListener('pointerdown',e=>{
  if(!e.isPrimary || e.button!==0) return
  const touch=e.pointerType!=='mouse'
  start={x:e.clientX,y:e.clientY,id:e.pointerId,touch}
  suppress=false
  if(touch){
    loop.draggable=false
    loop.setPointerCapture(e.pointerId)
  }
  statusLine.textContent=''
  aim(0,0,1)
})
loop.addEventListener('pointermove',e=>{
  if(!e.isPrimary || dragging) return
  const r=loop.getBoundingClientRect()
  if(!start){
    if(e.pointerType==='mouse') aim(((e.clientX-r.left)/r.width-.5)*.7,((e.clientY-r.top)/r.height-.5)*.7)
    return
  }
  const dx=e.clientX-start.x,dy=e.clientY-start.y
  if(Math.hypot(dx,dy)>10) suppress=true
  aim(clamp(dx/130),clamp(dy/95),1)
  if(start.touch && suppress){
    hint.textContent=dy<-56 && -dy>Math.abs(dx)
      ? shareable?'松手选择分享对象':'松手复制给助手的话'
      :'向上推，或松手取消'
  }
})
loop.addEventListener('pointerleave',()=>{if(!start && !dragging) aim()})
loop.addEventListener('pointercancel',()=>{if(!dragging){suppress=true;rest()}})
loop.addEventListener('pointerup',async e=>{
  if(!start || e.pointerId!==start.id || dragging) return
  const dy=start.y-e.clientY
  const up=start.touch && dy>56 && dy>Math.abs(start.x-e.clientX)
  if(Math.hypot(dy,start.x-e.clientX)>10) suppress=true
  rest()
  if(!up) return
  if(!shareable){primary.click();return}
  try{
    await navigator.share({text})
  }catch(error){
    statusLine.textContent=error.name==='AbortError'?'已取消分享。':'无法分享，请复制后粘贴给助手。'
  }
})
loop.addEventListener('click',e=>{
  if(!e.detail || (!dragging && !suppress)) primary.click()
})
const ghost=document.createElement('canvas')
ghost.width=184
ghost.height=110
loop.addEventListener('dragstart',e=>{
  if(start?.touch){e.preventDefault();return}
  dragging=suppress=true
  e.dataTransfer.clearData()
  e.dataTransfer.setData('text/plain',text)
  e.dataTransfer.effectAllowed='copy'
  const ctx=ghost.getContext('2d')
  if(render && ctx){
    render(.21,-.16,.7)
    ctx.clearRect(0,0,184,110)
    ctx.drawImage(canvas,0,0,184,104)
    e.dataTransfer.setDragImage(ghost,92,55)
  }
  hint.textContent='拖到输入框后松手'
  aim(.22,-.28,1)
})
loop.addEventListener('drag',e=>{
  if(dragging && start && (e.clientX || e.clientY))
    aim(clamp((e.clientX-start.x)/240),clamp((e.clientY-start.y)/190),1)
})
loop.addEventListener('dragend',e=>{
  rest()
  statusLine.textContent=e.dataTransfer.dropEffect==='copy'?'请在助手里核对内容，再决定是否发送。':'也可以点双环复制。'
})
window.addEventListener('pointerup',e=>{if(start && !start.touch && !dragging) rest()})
window.addEventListener('blur',()=>{if(!dragging) rest()})
function clearFeedback() {
  document.getElementById('step').textContent = ''
  document.querySelectorAll('.guide [role=status]').forEach(node => { node.textContent = '' })
}

for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    const source = document.getElementById(button.dataset.copy)
    const status = button.nextElementSibling
    clearFeedback()
    try {
      await navigator.clipboard.writeText(source.textContent)
      status.textContent = source.id === 'address'
        ? '地址已复制，请粘贴到助手的设置里。'
        : '已复制，请粘贴到和助手的对话里发送。'
    } catch {
      source.closest('details').open = true
      source.focus({ preventScroll: true })
      source.scrollIntoView({ block: 'start' })
      const range = document.createRange()
      range.selectNodeContents(source)
      const selection = window.getSelection()
      selection.removeAllRanges()
      selection.addRange(range)
      source.previousElementSibling.textContent =
        '没能自动复制。请长按选中的文字，或用键盘复制。'
    }
  })
}
