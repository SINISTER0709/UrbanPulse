import {useEffect} from 'react';import L from 'leaflet';import {MapContainer,TileLayer,CircleMarker,Marker,Popup,useMap,useMapEvents} from 'react-leaflet';import {Link} from 'react-router-dom';import {Plus,Minus,LocateFixed} from 'lucide-react';import {CATEGORY_LABELS,DEFAULT_CENTER} from '../types/urbanpulse';
const TILE=<TileLayer attribution="&copy; OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"/>;
export const pinColor=(i:any)=>i.urgent_review_flag||i.severity==='Critical'?'#DC2626':i.severity==='High'?'#F97316':i.severity==='Medium'?'#2563EB':'#94A3B8';
export function IncidentMap({items,center,zoom=13}:any){return <MapContainer center={center||DEFAULT_CENTER} zoom={zoom}>{TILE}{items.map((i:any)=><CircleMarker key={i.id} center={[i.location?.latitude??i.latitude??28.4506,i.location?.longitude??i.longitude??77.5842]} radius={9} pathOptions={{color:'#fff',weight:2,fillColor:pinColor(i),fillOpacity:1}}>
<Popup><p className="font-semibold">{CATEGORY_LABELS[i.category as keyof typeof CATEGORY_LABELS]}</p><p>Priority score: {i.priority_score}</p><p>Linked reports: {i.reports?.length??1}</p><Link className="text-brand font-semibold" to={'/admin/incidents/'+i.id}>Open triage</Link></Popup></CircleMarker>)}</MapContainer>}
export const LIVE_COLORS:any={open:'#DC2626',progress:'#F97316',unassigned:'#8B5CF6',resolved:'#16A34A'};
export const liveState=(i:any)=>['resolved','closed'].includes(i.status)?'resolved':i.status==='in_progress'?'progress':!i.assignments?.length?'unassigned':'open';
const drop=(c:string)=>L.divIcon({className:'',html:`<div class="drop" style="background:${c}"><i></i></div>`,iconSize:[26,26],iconAnchor:[13,26],popupAnchor:[0,-26]});
function Ctl(){const m=useMap();const b='w-8 h-8 grid place-items-center bg-white border border-slate-200 rounded-md shadow text-slate-700 hover:bg-slate-50';
return <div className="absolute right-2 top-1/2 -translate-y-1/2 z-[1000] flex flex-col gap-1.5"><button aria-label="Zoom in" className={b} onClick={()=>m.zoomIn()}><Plus size={16}/></button><button aria-label="Zoom out" className={b} onClick={()=>m.zoomOut()}><Minus size={16}/></button><button aria-label="Locate me" className={b} onClick={()=>m.locate({setView:true,maxZoom:15})}><LocateFixed size={16}/></button></div>}
export const LiveMap=({items}:any)=><MapContainer center={DEFAULT_CENTER} zoom={13} zoomControl={false}>{TILE}{items.map((i:any)=><Marker key={i.id} position={[i.location?.latitude??i.latitude??28.4506,i.location?.longitude??i.longitude??77.5842]} icon={drop(LIVE_COLORS[liveState(i)])}>
<Popup><p className="font-semibold">{CATEGORY_LABELS[i.category as keyof typeof CATEGORY_LABELS]}</p><p>Priority score: {i.priority_score}</p><Link className="text-brand font-semibold" to={'/admin/map/'+i.id}>Open ticket</Link></Popup></Marker>)}<Ctl/></MapContainer>;
const FlyTo=({p,force}:any)=>{const m=useMap();useEffect(()=>{if(force||!m.getBounds().contains(p))m.setView(p,Math.max(m.getZoom(),15))},[p[0],p[1],force]);return null};
const icon=L.divIcon({className:'',html:'<div class="pin"></div>',iconSize:[22,22],iconAnchor:[11,11]});
const Click=({set}:any)=>{useMapEvents({click:e=>set([e.latlng.lat,e.latlng.lng])});return null};
export const LocationPicker=({pos,set,readOnly=false}:any)=>(
  <MapContainer
    center={pos}
    zoom={readOnly ? 16 : 15}
    scrollWheelZoom={false}
    doubleClickZoom={!readOnly}
    dragging={!readOnly}
    touchZoom={!readOnly}
    boxZoom={!readOnly}
    keyboard={!readOnly}
    zoomControl={!readOnly}
  >
    {TILE}
    {!readOnly && <Click set={set} />}
    <FlyTo p={pos} force={readOnly} />
    <Marker
      position={pos}
      icon={icon}
      draggable={!readOnly}
      eventHandlers={
        readOnly
          ? undefined
          : {
              dragend: (e: any) => {
                const p = e.target.getLatLng();
                set([p.lat, p.lng]);
              },
            }
      }
    />
  </MapContainer>
);
