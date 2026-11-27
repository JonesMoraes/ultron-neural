type Point = {x:number;y:number};
export type ProjectionRect = Point & {width:number;height:number};

/** A bowed current between the character and a point on the panel perimeter. */
export function projectionPoint(source:Point, rect:ProjectionRect, seed:number, progress:number, returning:boolean):Point {
  const edge=seed*4, side=Math.floor(edge)%4, along=edge-Math.floor(edge);
  const end=side===0?{x:rect.x+rect.width*along,y:rect.y}:
    side===1?{x:rect.x+rect.width,y:rect.y+rect.height*along}:
    side===2?{x:rect.x+rect.width*(1-along),y:rect.y+rect.height}:
    {x:rect.x,y:rect.y+rect.height*(1-along)};
  const t=returning?1-progress:progress;
  if(t<=0)return {...source};
  if(t>=1)return end;
  const u=t*t*(3-2*t), arc=Math.sin(Math.PI*u);
  return {x:source.x+(end.x-source.x)*u+Math.sin(seed*19)*arc*55,
    y:source.y+(end.y-source.y)*u-Math.cos(seed*11)*arc*65};
}
