// The cast shares a stage coordinate system. Limbs, props and expressions are
// drawn in local coordinates so each actor can anticipate and follow a gesture.
export function playRescue(canvas: HTMLCanvasElement, finish: () => void) {
  const c = canvas.getContext("2d");
  if (!c) { finish(); return () => {}; }
  const ink = "#252339", cream = "#fff0c9", gold = "#ffba52";
  const clamp = (v: number) => Math.max(0, Math.min(1, v));
  const ease = (t: number, a: number, b: number) => {
    const n = clamp((t-a)/(b-a));
    return n*n*(3-2*n);
  };
  function group(x: number,y: number,angle: number,draw: () => void) {
    c!.save(); c!.translate(x,y); c!.rotate(angle); draw(); c!.restore();
  }
  function shape(d: string, fill: string, stroke = ink, width = 3) {
    const p = new Path2D(d);
    c!.fillStyle=fill; c!.fill(p);
    if (stroke) { c!.strokeStyle=stroke; c!.lineWidth=width; c!.stroke(p); }
  }
  function oval(x:number,y:number,rx:number,ry:number,color:string,edge=false) {
    c!.beginPath(); c!.ellipse(x,y,rx,ry,0,0,Math.PI*2);
    c!.fillStyle=color; c!.fill();
    if(edge){ c!.strokeStyle=ink;c!.lineWidth=2.8;c!.stroke(); }
  }
  function line(x:number,y:number,u:number,v:number,color:string,width:number) {
    c!.beginPath();c!.moveTo(x,y);c!.lineTo(u,v);c!.strokeStyle=color;c!.lineWidth=width;c!.stroke();
  }
  function ring(x:number,y:number,r:number) {
    oval(x,y,r,r,"#98dfd4",true); oval(x,y,r*.59,r*.59,"#344254",true);
  }
  type Role = "glu"|"sugar"|"broccoli"|"water";
  function actor(role:Role,x:number,y:number,lean:number,stride:number,t:number,arm:number,happy=false) {
    group(x,y,lean,()=>{
      for(const side of [-1,1]){
        const foot=side*(10+stride*8);
        const lift=Math.max(0,side*stride)*7;
        line(side*9,-9,foot,5-lift,ink,5);
        oval(foot+2,5-lift,8,3.8,role==="sugar"?"#b67767":cream,true);
      }
      const drop=role==="glu"||role==="water";
      if(drop){
        shape("M-23 -28 Q-24 -39 -13 -53 Q-2 -65 0 -78 Q7 -66 20 -48 Q33 -26 19 -15 Q0 -1 -17 -15 Q-23 -20 -23 -28Z",role==="glu"?"#ed5458":"#58c6ca");
        shape("M-19 -29 Q-22 -42 -5 -58 Q-12 -45 -12 -35 Q-14 -28 -19 -29Z",role==="glu"?"#ffaca0":"#c2f4dd","");
        if(role==="water")shape("M-22 -48 Q0 -43 19 -52 L22 -45 Q4 -36 -24 -41 L-34 -34 L-29 -45Z","#f1a150");
      }else if(role==="sugar"){
        shape("M-23 -57 L13 -64 L28 -53 L25 -17 L-10 -10 L-25 -21Z","#efe2bc");
        shape("M-23 -57 L-9 -48 L27 -54 L13 -64Z","#fff2cd");
        shape("M-23 -57 L-9 -48 L-10 -11 L-25 -21Z","#c39993");
        for(let i=0;i<15;i++)oval(-5+(i*13)%27,-47+(i*7)%27,1,.8,"#c6a99a");
        shape("M-21 -20 L21 -24 L20 -18 L-16 -13 L-27 -5 L-24 -16Z","#a94450");
      }else{
        shape("M-15 -50 L14 -50 Q8 -29 17 -15 Q1 -7 -13 -14 Q-6 -31 -15 -50Z","#88be71");
        for(const [u,v,r] of [[-19,-47,13],[-17,-60,12],[-3,-68,13],[13,-64,12],[23,-54,12],[11,-48,13],[-3,-51,12]]) {
          oval(u,v,r,r,"#438864",true);oval(u-3,v-4,4,2,"#83b974");
        }
      }
      const face=role==="broccoli"?-30:role==="sugar"?-37:-33;
      const blink=Math.cos(t*4.6+(role==="glu"?1:3))>.993;
      for(const side of [-1,1]){
        oval(4+side*7,face,2.4,blink?1:4,ink);
        if(role==="sugar")line(4+side*5,face-5,4+side*10,face-8,ink,2.5);
      }
      shape(happy?'M-1 '+(face+7)+' q6 7 13 -2 q-2 13 -13 2Z':'M2 '+(face+9)+' q4 -4 8 -1',happy?ink:"transparent",ink,2);
      line(-17,-29,-24,-18+stride*3,ink,4);oval(-24,-18+stride*3,4,4,cream,true);
      group(16,-28,arm,()=>{
        line(0,0,15,2,ink,4);
        if(role==="broccoli")shape("M15 3 L19 -4 Q22 -21 29 -42 Q34 -49 39 -44 Q43 -41 39 -33 L23 -2 L19 5Z","#d49a5e");
        if(role==="water"&&t<5.8){ring(20,0,6);line(21,7,20,12,cream,2);ring(19,17,5);}
        oval(15,2,5,4,cream,true);
      });
    });
  }
  let frame=0, start:number|undefined;
  function draw(now:number) {
    if(!c || !canvas.isConnected)return;
    start??=now;
    const t=(now-start)/1000;
    if(t>=8){finish();return;}
    const w=canvas.clientWidth,h=canvas.clientHeight;
    const density=Math.min(window.devicePixelRatio||1,1.75);
    if(canvas.width!==Math.round(w*density)||canvas.height!==Math.round(h*density)){
      canvas.width=Math.round(w*density);canvas.height=Math.round(h*density);
    }
    c.setTransform(density,0,0,density,0,0);
    const sky=c.createLinearGradient(0,0,0,h);
    sky.addColorStop(0,"#222338");sky.addColorStop(.62,"#895967");sky.addColorStop(1,"#2c3442");
    c.fillStyle=sky;c.fillRect(0,0,w,h);
    const scale=Math.min(w/335,h/240)*(1+.07*(1-ease(t,1.5,2.4))+.05*ease(t,6,7.5));
    const floor=h*.61;
    c.save();c.translate(w/2,floor);c.scale(scale,scale);
    const hit=Math.sin((t-4)*75)*3*ease(t,3.96,4)*(1-ease(t,4,4.28));
    c.translate(hit,0);c.lineJoin="round";c.lineCap="round";
    const span=w/scale/2,top=-floor/scale,bottom=(h-floor)/scale;
    oval(76,Math.max(top+23,-122),23,23,"#e5ad86");
    for(let i=0;i<58;i++){
      const x=((i*79)%463)-231,y=top+((i*37)%107);
      oval(x,y,.6,.7,"#f6cc9f");
    }
    for(let i=-8;i<=8;i++){
      const x=i*31-7, roof=-50-Math.abs(Math.sin(i*6.9))*34;
      shape('M'+x+' 0 v'+roof+' l12 -9 v8 l18 -8 V0Z',"#41394b","");
      for(let k=0;k<3;k++)line(x+5+k*7,roof+15,x+5+k*7,roof+20,"#bd8476",2);
    }
    c.fillStyle="#303749";c.fillRect(-span,-2,span*2,bottom+3);
    line(-span,-2,span,-2,"#d49a85",2);
    for(let i=-8;i<=8;i++)line(i*36,0,i*95,bottom,"#404052",1);
    for(let i=1;i<8;i++)line(-span,i*i*4,span,i*i*4,"#484452",1);
    const release=ease(t,4.15,5.45), leap=Math.sin(Math.PI*ease(t,5.3,6.65));
    const gluX=-13+20*ease(t,5.15,6.8);
    oval(gluX,4,22,3,"#202232");
    actor("glu",gluX,-leap*41,leap*.23,leap,t,-leap*1.7,t>4.3);
    // Iron grille drops around Glu. The two broken halves pivot out from the floor.
    const gate=-158*(1-ease(t,.25,1));
    for(const side of [-1,1])group(-13+side*31,gate,side*release*1.42,()=>{
      c!.globalAlpha=1-release*.85;
      for(let k=0;k<3;k++){
        const x=-side*k*10;
        line(x,0,x,-83,"#232536",4);line(x-1,-1,x-1,-82,"#a69189",1);
      }
      line(0,-82,-side*30,-82,"#373041",6);line(0,-18,-side*30,-18,"#494554",4);
    });
    group(-13+release*39,-32+release*41,release*2.7,()=>{
      ring(0,-3,5);shape("M-7 -3 H7 V9 H-7Z",gold);
    });
    const run=ease(t,1.55,3.3), catchUp=ease(t,2.05,5.65);
    const swing=-1.65*ease(t,3.25,3.83)+2.6*ease(t,3.83,4.02)-.9*ease(t,4.03,4.65);
    actor("broccoli",-span-60+(span-2)*run,5-Math.abs(Math.sin(t*16))*5*(1-run),.12*run,sinRun(run,t),t,swing,true);
    const recoil=ease(t,4,4.3);
    actor("sugar",49+recoil*21,1-Math.sin(recoil*Math.PI)*18,-.12+recoil*.32,Math.sin(t*6)*.3,t,-.6+recoil*.8);
    const waterX=span+70-(span-25)*catchUp;
    group(waterX,4,0,()=>{c!.scale(-1,1);actor("water",0,-Math.abs(sinRun(catchUp,t))*5,-.1,sinRun(catchUp,t),t,-.35,true);});
    if(t>5.55){const snap=ease(t,5.55,5.85);ring(87,-21,5+3*(1-snap));line(91,-19,99,-15,cream,2);ring(100,-14,4);}
    const sparks=ease(t,3.95,4.48);
    if(sparks>0&&sparks<1)for(let i=0;i<10;i++){
      const a=i*.628,r=8+sparks*26;
      line(-28+Math.cos(a)*r,-40+Math.sin(a)*r,-28+Math.cos(a)*(r+8*(1-sparks)),-40+Math.sin(a)*(r+8*(1-sparks)),gold,2);
    }
    c.restore();
    canvas.parentElement?.style.setProperty("--credit",String(ease(t,6.55,7.25)));
    frame=requestAnimationFrame(draw);
  }
  function sinRun(progress:number,t:number){return Math.sin(t*16)*Math.sin(progress*Math.PI);}
  frame=requestAnimationFrame(draw);
  return ()=>cancelAnimationFrame(frame);
}
