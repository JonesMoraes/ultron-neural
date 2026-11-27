// Didactic composition. Distances, radii and periods are deliberately compressed.
export const SOLAR_BODIES=[
 {id:'sol',name:'Sol',orbit:0,radius:3.1,speed:0,phase:0},
 {id:'mercurio',name:'Mercúrio',orbit:5,radius:.52,speed:.13,phase:.4},
 {id:'venus',name:'Vênus',orbit:7.6,radius:.8,speed:.10,phase:2.4},
 {id:'terra',name:'Terra',orbit:10.3,radius:.85,speed:.08,phase:4.6},
 {id:'marte',name:'Marte',orbit:13,radius:.64,speed:.066,phase:3.5},
 {id:'jupiter',name:'Júpiter',orbit:17,radius:1.75,speed:.045,phase:5.6},
 {id:'saturno',name:'Saturno',orbit:21,radius:1.2,speed:.034,phase:1.3},
 {id:'urano',name:'Urano',orbit:25,radius:1,speed:.026,phase:3.8},
 {id:'netuno',name:'Netuno',orbit:29,radius:.95,speed:.020,phase:.2},
];
type Sample={targetPositions:Float32Array;targetColors:Float32Array};
export function solarCenter(index:number,time:number){
 const b=SOLAR_BODIES[index],a=b.phase+time*b.speed;
 return {x:Math.cos(a)*b.orbit,y:Math.sin(a)*b.orbit*.65,z:Math.sin(a)*b.orbit*.3};
}
export function createSolarSystem(count:number,sample:(id:string,n:number)=>Sample){
 const targetPositions=new Float32Array(count*3),targetColors=new Float32Array(count*3);
 const local=new Float32Array(count*3),owner=new Int8Array(count).fill(-1);
 let offset=0;
 SOLAR_BODIES.forEach((body,index)=>{
  const n=Math.floor(count*(index===0?.20:.065)),part=sample(body.id,n);
  let extent=0;for(let i=0;i<n;i++)extent=Math.max(extent,Math.hypot(...part.targetPositions.subarray(i*3,i*3+3)));
  const scale=body.radius/(extent||1)*(body.id==='saturno'?1.8:1);
  for(let i=0;i<n;i++){owner[offset+i]=index;for(let k=0;k<3;k++){local[(offset+i)*3+k]=part.targetPositions[i*3+k]*scale;targetColors[(offset+i)*3+k]=part.targetColors[i*3+k];}}
  offset+=n;
 });
 const remaining=count-offset;
 for(let i=0;i<remaining;i++){
  const b=SOLAR_BODIES[1+i%8],angle=Math.floor(i/8)/Math.ceil(remaining/8)*Math.PI*2,j=(offset+i)*3;
  local[j]=Math.cos(angle)*b.orbit;local[j+1]=Math.sin(angle)*b.orbit*.65;local[j+2]=Math.sin(angle)*b.orbit*.3;
  targetColors.set([.32,.20,.065],j);
 }
 const result={planetId:'sistema_solar',targetPositions,targetColors,axialTilt:0,rotationSpeed:0,local,owner};
 updateSolarSystem(result,0);return result;
}
export function updateSolarSystem(data:ReturnType<typeof createSolarSystem>,time:number){
 const centers=SOLAR_BODIES.map((_,i)=>solarCenter(i,time));
 for(let i=0;i<data.owner.length;i++){
  const p=data.owner[i]>=0?centers[data.owner[i]]:null,j=i*3;
  data.targetPositions[j]=data.local[j]+(p?.x||0);
  data.targetPositions[j+1]=data.local[j+1]+(p?.y||0);
  data.targetPositions[j+2]=data.local[j+2]+(p?.z||0);
 }
}
