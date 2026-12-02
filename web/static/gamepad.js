"use strict";

// Rounded superellipsoids form the shell and switches. Torus meshes form the lit collars.
(function startGamepad() {
  const canvas = document.querySelector(".visual canvas");
  if (!canvas) return;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  if (reduced.matches) {
    reduced.addEventListener("change", startGamepad, {once:true});
    return;
  }
  const gl = canvas.getContext("webgl", {alpha:true, antialias:true, premultipliedAlpha:false});
  if (!gl) return;
  const vertex = `
    attribute vec3 position, normal;
    uniform vec3 size, center, tilt;
    uniform float yaw, pitch;
    varying vec3 n, point;
    mat3 rx(float a){float c=cos(a),s=sin(a);return mat3(1.,0.,0.,0.,c,s,0.,-s,c);}
    mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0.,-s,0.,1.,0.,s,0.,c);}
    mat3 rz(float a){float c=cos(a),s=sin(a);return mat3(c,s,0.,-s,c,0.,0.,0.,1.);}
    void main(){
      mat3 local=rz(tilt.z)*ry(tilt.y)*rx(tilt.x);
      mat3 view=rx(pitch)*ry(yaw)*rz(-0.09);
      point=view*(center+local*(position*size));
      n=view*local*(normal/size);
      float depth=6.5-point.z;
      gl_Position=vec4(point.x*3.1,point.y*4.15,-point.z,depth);
    }`;
  const fragment = `
    precision mediump float;
    varying vec3 n, point;
    uniform vec3 pigment;
    uniform float glow;
    void main(){
      vec3 N=normalize(n), V=normalize(vec3(0.,0.,6.5)-point);
      vec3 L=normalize(vec3(-.6,.9,1.)), R=normalize(vec3(.8,-.4,.7));
      float a=max(dot(N,L),0.), b=max(dot(N,R),0.);
      float shine=pow(max(dot(N,normalize(L+V)),0.),38.);
      float rim=pow(1.-max(dot(N,V),0.),2.7);
      vec3 col=pigment*(.26+.73*a+.30*b+glow)+vec3(.95,.90,.82)*shine*.56+
               rim*mix(vec3(.18,.50,.65),vec3(.85,.46,.16),smoothstep(-.4,.75,N.x))*.65;
      gl_FragColor=vec4(col,1.);
    }`;
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]) {
    const shader=gl.createShader(type);
    gl.shaderSource(shader,source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) return;
    gl.attachShader(program,shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) return;
  gl.useProgram(program);
  const u={};
  for (const key of ["size","center","tilt","yaw","pitch","pigment","glow"]) u[key]=gl.getUniformLocation(program,key);
  const pos=gl.getAttribLocation(program,"position"), norm=gl.getAttribLocation(program,"normal");
  gl.enableVertexAttribArray(pos);
  gl.enableVertexAttribArray(norm);
  gl.enable(gl.DEPTH_TEST);
  const tau=Math.PI*2;
  const signed=(x,p)=>Math.sign(x)*Math.pow(Math.abs(x),p);
  function mesh(power, ring=false) {
    const data=[], faces=[], rows=24, cols=48;
    function surface(v,h) {
      if (ring) return [(1+.06*Math.cos(v))*Math.cos(h),(1+.06*Math.cos(v))*Math.sin(h),.06*Math.sin(v)];
      const c=signed(Math.cos(v),power);
      return [c*signed(Math.cos(h),power),c*signed(Math.sin(h),power),signed(Math.sin(v),power)];
    }
    for (let i=0;i<=rows;i++) for (let j=0;j<=cols;j++) {
      const v=ring ? i*tau/rows : (i/rows-.5)*Math.PI;
      const h=j*tau/cols;
      const p=surface(v,h);
      const n=ring ? [Math.cos(v)*Math.cos(h),Math.cos(v)*Math.sin(h),Math.sin(v)] :
        p.map(c=>signed(c,2/power-1));
      data.push(...p,...n);
      if(i<rows && j<cols){const k=i*(cols+1)+j;faces.push(k,k+1,k+cols+1,k+1,k+cols+2,k+cols+1);}
    }
    const points=gl.createBuffer(), indices=gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER,points);
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(data),gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indices);
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(faces),gl.STATIC_DRAW);
    return {points,indices,count:faces.length};
  }
  const round=mesh(1), shell=mesh(.68), key=mesh(.36), ring=mesh(1,true);
  const carbon=[.09,.12,.17], dark=[.036,.051,.08], copper=[.75,.39,.17], aqua=[.23,.89,1], pearl=[.67,.76,.83];
  function draw(shape,center,size,color,tilt=[0,0,0],glow=0) {
    gl.bindBuffer(gl.ARRAY_BUFFER,shape.points);
    gl.vertexAttribPointer(pos,3,gl.FLOAT,false,24,0);
    gl.vertexAttribPointer(norm,3,gl.FLOAT,false,24,12);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,shape.indices);
    gl.uniform3fv(u.center,center);gl.uniform3fv(u.size,size);gl.uniform3fv(u.tilt,tilt);
    gl.uniform3fv(u.pigment,color);gl.uniform1f(u.glow,glow);
    gl.drawElements(gl.TRIANGLES,shape.count,gl.UNSIGNED_SHORT,0);
  }
  function frame(t) {
    const swing=Math.sin(t), wave=(phase)=>(1+Math.sin(t+phase))/2;
    gl.viewport(0,0,canvas.width,canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
    gl.uniform1f(u.yaw,-.26+.16*swing);gl.uniform1f(u.pitch,-.39+.08*Math.cos(t));
    const spread=.10*Math.pow(wave(-1.5),4);
    for (const side of [-1,1]) {
      const angle=side*.34;
      draw(shell,[side*(1.12+spread),-.32-spread*.45,-.02],[.48,.93,.33],carbon,[0,0,angle]);
      draw(shell,[side*(1.21+spread),-.57-spread*.55,-.09],[.39,.69,.27],dark,[0,0,angle]);
      draw(key,[side*(.96+spread*.55),.61+spread*.5,-.04-.08*wave(side)],[.41,.2,.17],copper,[-.17*wave(side),0,-side*.12]);
    }
    draw(shell,[0,.15,0],[1.51,.64,.34],carbon);
    draw(key,[0,.43,.307+spread*.55],[.43,.17,.061],dark);
    draw(key,[0,.51,.37+spread*.55],[.31,.014,.014],aqua,[0,0,0],.25+.4*wave(0));
    for(const side of [-1,1]){
      const x=side*.49, y=-.27;
      const a=.23*Math.sin(t+side), b=.21*Math.cos(t+side);
      draw(round,[x,y,.27],[.30,.30,.11],dark);
      draw(ring,[x,y,.34],[.245,.245,.21],side<0?copper:aqua,[0,0,0],.2);
      draw(round,[x+.07*b,y-.07*a,.37],[.14,.14,.12],pearl,[a,b,0]);
      draw(shell,[x+.19*b,y-.19*a,.47],[.221,.221,.084],carbon,[a,b,0]);
      draw(ring,[x+.24*b,y-.24*a,.539],[.145,.145,.12],dark,[a,b,0]);
    }
    const rock=.12*swing;
    draw(key,[-.99,.23,.36],[.23,.08,.07],pearl,[rock,0,0]);
    draw(key,[-.99,.23,.37],[.08,.23,.07],pearl,[rock,0,0]);
    const colors=[aqua,copper,[.72,.46,.93],[.4,.83,.62]];
    for(let i=0;i<4;i++){
      const a=i*Math.PI/2, x=.99+.195*Math.cos(a), y=.22+.195*Math.sin(a);
      const press=.08*Math.pow(wave(i*Math.PI/2),5);
      draw(round,[x,y,.30],[.115,.115,.045],dark);
      draw(shell,[x,y,.386-press],[.085,.085,.07],colors[i]);
    }
    for(const side of [-1,1]) draw(key,[side*.22,.08,.36-.024*wave(side)],[.075,.031,.023],pearl,[0,0,side*.13]);
    canvas.classList.add("ready");
  }
  let visible=false, id=0, elapsed=0, previous=0;
  function tick(now){
    if(previous) elapsed+=Math.min(now-previous,80);
    previous=now;
    frame(elapsed*.0008);
    id=requestAnimationFrame(tick);
  }
  function update(){
    cancelAnimationFrame(id);
    previous=0;
    if(document.hidden || !visible || reduced.matches){canvas.classList.remove("ready");return;}
    id=requestAnimationFrame(tick);
  }
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;update();}).observe(canvas);
  document.addEventListener("visibilitychange",update);
  reduced.addEventListener("change",update);
  canvas.addEventListener("webglcontextlost",()=>{cancelAnimationFrame(id);canvas.classList.remove("ready");});
})();
