import {AbsoluteFill, Audio, Composition, Easing, interpolate, registerRoot, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import scenes from './scenes.json';

const C = {black:'#0B0710', plum:'#1C102A', dark:'#120B20', edge:'#70468F', violet:'#C65BFF', white:'#FFFFFF', mute:'#E0C6F2', pink:'#FF2E93'};
const css = `@font-face{font-family:Anton;src:url('${staticFile('fontes/Anton-Regular.ttf')}')}@font-face{font-family:Poppins;src:url('${staticFile('fontes/Poppins-Bold.ttf')}')}`;
type Cue = {start:number; end:number; words:{text:string; start:number}[]};
type Beat = (typeof scenes)[number] & {cues?:Cue[]};
type Props = {beats?:Beat[]; voiced?:boolean; duration?:number};
const planned = scenes.map(s=>({...s, seconds:6.4}));
const smooth = (value:number, a:number,b:number,x:number,y:number) => interpolate(value,[a,b],[x,y],{easing:Easing.bezier(.22,.61,.36,1),extrapolateLeft:'clamp',extrapolateRight:'clamp'});

const Figure = ({x,y,color=C.violet,alpha=1}:{x:number;y:number;color?:string;alpha?:number}) =>
  <g transform={`translate(${x} ${y})`} opacity={alpha} stroke={color} strokeWidth="9" strokeLinecap="round" fill="none">
    <circle cy="-49" r="19" fill={C.dark}/><path d="M0 -28V43M-39 7 0 -15 38 3M0 40 -28 83M0 40 31 83"/>
  </g>;

const Phone = ({x,y,angle,t,small=false,call=false}:{x:number;y:number;angle:number;t:number;small?:boolean;call?:boolean}) =>
  <g transform={`translate(${x} ${y}) rotate(${angle}) scale(${small ? .65:1})`}>
    <rect x="-126" y="-202" width="250" height="405" rx="46" fill={C.plum} stroke={C.violet} strokeWidth="4"/>
    <rect x="-117" y="-198" width="228" height="382" rx="40" fill={C.black} stroke={C.mute} strokeWidth="3"/>
    <rect x="-102" y="-177" width="198" height="341" rx="29" fill="url(#screen)"/>
    <rect x="-29" y="-163" width="52" height="8" rx="4" fill={C.black}/>
    {call ? <>
      <circle cy="-66" r={38+5*Math.sin(t*8)} fill="none" stroke={C.violet} strokeWidth="3"/>
      <path d="M-18 -83c-8 6 3 22 14 30 10 8 24 12 29 3l-12-9-7 4q-12-5-17-17l4-7z" fill={C.white}/>
      <text x="0" y="20" fill={C.white} textAnchor="middle" fontFamily="Poppins" fontSize="18">CHÃO</text>
      <rect x="-72" y="65" width="144" height="46" rx="23" fill={C.violet}/>
      <text x="0" y="94" fill={C.black} textAnchor="middle" fontFamily="Poppins" fontSize="15">ATENDER</text>
    </> : <>
    <path d="M-90 -96 84 -15M-91 8 81 82M-29 -140 -72 138M56 -128 23 139" stroke={C.edge} strokeWidth="2" opacity=".8"/>
    <path d="M-75 73 -44 32 21 38 48 -28 67 -47" fill="none" stroke={C.violet} strokeWidth="4" strokeDasharray="8 7"/>
    <circle cx="48" cy="-28" r={16+5*Math.sin(t*7)} fill="none" stroke={C.violet} strokeWidth="2"/>
    <circle cx="48" cy="-28" r="6" fill={C.white}/>
    </>}
    <path d="M-36 146H30" stroke={C.white} strokeWidth="4" strokeLinecap="round"/>
  </g>;

function Graphic({mode,t,progress}:{mode:string;t:number;progress:number}) {
  const fall = smooth(t%3.2,.34,2.1,0,226);
  const pulse = Math.sin(t*3);
  const terminal = mode==='patch';
  const freeze = mode==='return' || mode==='end';
  const map = ['fall','split','return','end'].includes(mode);
  return <svg viewBox="0 0 920 570" width="920" height="570" style={{overflow:'hidden'}}>
    <defs>
      <linearGradient id="screen" x2="1" y2="1"><stop stopColor={C.plum}/><stop offset="1" stopColor={C.edge}/></linearGradient>
      <linearGradient id="depth" x2="0" y2="1"><stop stopColor={C.violet} stopOpacity=".38"/><stop offset="1" stopColor={C.black} stopOpacity="0"/></linearGradient>
      <radialGradient id="light"><stop stopColor={C.violet} stopOpacity=".27"/><stop offset="1" stopColor={C.violet} stopOpacity="0"/></radialGradient>
    </defs>
    <ellipse cx="460" cy="300" rx="440" ry="265" fill="url(#light)"/>
    <g stroke={C.edge} fill="none" opacity=".45"><rect x="120" y="42" width="680" height="467" rx="22"/>
      <path d="M85 87V42h45m660 0h45v45M85 464v45h45m660 0h45v-45" strokeWidth="4"/>
      <circle cx="460" cy="274" r="184" strokeDasharray="3 13"/><circle cx="460" cy="274" r="132"/>
    </g>
    {map && <>
      <path d="M61 307 526 208 852 312 386 414Z" fill={C.dark} stroke={C.violet} strokeWidth="2"/>
      {Array.from({length:8},(_,i)=> <g key={i} stroke={C.edge} strokeWidth="1.5"><path d={`M${72+i*55} ${310-i*12}l324 104`}/><path d={`M${75+i*39} ${312+i*12}l466 -102`}/></g>)}
      <path d="M343 337 491 293 588 332 444 376Z" fill={freeze?C.plum:C.black} stroke={C.violet} strokeWidth="3" strokeDasharray={freeze?'0':'12 9'}/>
      {!freeze && <path d="M343 337 444 376 588 332 560 514 446 557 365 499Z" fill="url(#depth)"/>}
      <Phone x={mode==='fall'?590:mode==='end'?534:580} y={freeze?222+pulse*6:174+fall*.39} angle={freeze?-9:-15+fall*.17} t={t} small={mode==='split'||mode==='return'} call={mode==='end'}/>
      {(mode==='split'||mode==='fall') && <Figure x={420} y={227+fall*.96} color={C.white} alpha={Math.max(.2,1-fall/290)}/>}
      {mode==='return' && <path d="m326 260 25 26 64 -69" fill="none" stroke={C.white} strokeWidth="9" strokeLinecap="round" strokeLinejoin="round"/>}
    </>}
    {terminal && <g transform={`translate(150 ${137+pulse*5})`}>
      <rect width="620" height="291" rx="20" fill={C.black} stroke={C.violet} strokeWidth="3"/>
      <path d="M0 64H620M43 152H577M43 218H577" stroke={C.edge} strokeWidth="2"/>
      {[38,66,94].map((x,i)=><circle key={x} cx={x} cy="32" r="6" fill={i===0?C.violet:C.edge}/>)}
      <text x="43" y="123" fill={C.white} fontSize="31" fontFamily="Poppins">930.087.001</text>
      <text x="43" y="193" fill={C.mute} fontSize="23" fontFamily="Poppins">PS5 / XBOX SERIES X|S</text>
      <text x="43" y="256" fill={C.violet} fontSize="23" fontFamily="Poppins">CELULAR · COLISÃO DO MAPA</text>
    </g>}
    {(mode==='ghost'||mode==='merge') && <g transform="translate(460 283) scale(2.12)">
      <ellipse cy="92" rx="99" ry="13" fill={C.plum} stroke={C.edge}/>
      <Figure x={mode==='merge'?(-47+progress*58):0} y={-11} color={C.white} alpha={mode==='ghost'?.13+.75*(1-progress):.96}/>
      {mode==='merge'&&<Figure x={47-progress*41} y={-7} alpha={.85}/>}
      <path d="M-110 20H110" transform={`translate(0 ${Math.sin(t*3)*55})`} stroke={C.violet} opacity=".8" strokeDasharray="3 4"/>
    </g>}
    {mode==='heat' && <g transform="translate(160 102)">
      {Array.from({length:9},(_,i)=><path key={i} d={`M0 ${42+i*31} Q150 ${i*31+42+Math.sin(t*4+i)*67} 300 ${42+i*31} T600 ${42+i*31}`} fill="none" stroke={i===4?C.white:C.violet} strokeWidth={i===4?5:2} opacity={i===4?.96:.57}/>)}
    </g>}
    {mode==='stars' && <g transform="translate(241 254)">
      {[0,1,2,3,4].map((i)=><path key={i} transform={`translate(${i*109} ${Math.sin(t*4-i)*10})`} d="M0 -39 11 -12 40 -10 18 9 25 37 0 22 -25 37 -18 9 -40 -10 -11 -12Z" fill={t>i*.39&&i<3?C.violet:C.dark} stroke={C.mute} strokeWidth="3"/>)}
      <rect x="35" y="94" width="365" height="8" rx="4" fill={C.edge}/><rect x="35" y="94" width={365*progress} height="8" rx="4" fill={C.violet}/>
    </g>}
    {mode==='camera' && <g transform={`translate(460 ${262+pulse*9})`} fill="none" stroke={C.white} strokeWidth="6">
      <rect x="-151" y="-93" width="302" height="188" rx="29" fill={C.dark}/>
      <circle r={61+pulse*3} stroke={C.violet}/><circle r="34" stroke={C.edge}/>
      <path d="M-80 -93l18 -33h106l22 33M-213 -78v-62h62m302 0h62v62m0 156v62h-62m-302 0h-62v-62" stroke={C.violet}/>
      <circle cx="109" cy="-52" r="7" fill={C.violet} stroke="none"/>
    </g>}
    <path d={`M115 535H${115+690*progress}`} stroke={C.violet} strokeWidth="3" opacity=".65"/>
  </svg>;
}

const captions = [
  ['Até o celular te jogava pra fora do mapa.','E isso entrou nas notas oficiais.'],
  ['A Rockstar confirmou a correção do bug.','O erro aparecia ao usar o telefone do jogo.'],
  ['Você pega o telefone.','E, de repente, cadê o chão?'],
  ['O celular era só o começo.','Tinha personagem ficando invisível.'],
  ['Outros personagens apareciam fundidos.','Dois bonecos pelo preço de um.'],
  ['O ar tremendo de calor também bugou.','A atualização corrigiu a distorção.'],
  ['A Rockstar ajustou o nível de procurado.','E mexeu no salvamento automático.'],
  ['Em Power Play, a câmera podia falhar.','Até virar o quadro podia travar.'],
  ['De todos os bugs, o meu favorito…','É o chão dando perdido por causa do telefone.'],
  ['A Rockstar diz que corrigiu o bug.','Pode atender. O chão tá na linha.'],
];

function Shot({beat,index}:{beat:Beat;index:number}) {
  const frame=useCurrentFrame();
  const {fps}=useVideoConfig();
  const t=frame/fps;
  const entry=spring({frame:frame+7,fps,config:{damping:18,stiffness:150,mass:.85}});
  const art=spring({frame:frame+2,fps,config:{damping:22,stiffness:125}});
  const exit=smooth(t,beat.seconds-.22,beat.seconds,0,1);
  const prog=smooth(t,0,beat.seconds,0,1);
  const cue=beat.cues?.find(c=>t>=c.start&&t<c.end);
  const active=cue?.words.reduce((last,w,index)=>w.start<=t?index:last,-1);
  const lines=captions[index];
  const sub=lines[t<beat.seconds*.49?0:1];
  const flash=.13*smooth(t,0,.22,1,0);
  const artScale=index===0||index===9?1.1:index===5?.97:1;
  return <AbsoluteFill style={{background:`radial-gradient(ellipse at ${30+prog*30}% 55%,${C.plum},${C.dark} 55%,${C.black} 85%)`,color:C.white}}>
    <div style={{position:'absolute',inset:0,backgroundImage:'repeating-linear-gradient(0deg, transparent 0 5px, rgba(218,185,255,.045) 6px 7px)',opacity:.3}}/>
    <div style={{position:'absolute',left:84,right:144,top:239,fontFamily:'Poppins',fontSize:22,letterSpacing:3,color:C.mute,opacity:entry}}>
      <span style={{display:'inline-block',marginRight:16,width:13,height:13,background:C.violet,transform:'rotate(45deg)'}}/>{beat.label}
    </div>
    <div style={{position:'absolute',left:80,top:302,right:131,fontFamily:'Anton',fontSize:index===1?116:127,lineHeight:1.04,letterSpacing:-.7,transform:`translateY(${36*(1-entry)-32*exit}px) scale(${.94+entry*.06})`,transformOrigin:'left center',opacity:Math.max(.12,entry)*(1-.55*exit)}}>
      {beat.title.split('\n').map((line,i)=><div key={line} style={{color:i===1?C.violet:C.white}}>{line}</div>)}
    </div>
    <div style={{position:'absolute',left:69,top:814,opacity:Math.max(.3,art),transform:`translateY(${(1-art)*25}px) scale(${artScale*(.9+art*.1+prog*.025)})`}}>
      <Graphic mode={beat.mode} t={t} progress={prog}/>
    </div>
    <div key={cue?.start ?? sub} style={{position:'absolute',left:114,right:157,top:1393,textAlign:'center',minHeight:106,fontFamily:'Poppins',fontSize:cue?61:43,lineHeight:1.17,textShadow:`0 3px 0 ${C.black},0 9px 22px ${C.black}`}}>
      {beat.cues ? cue?.words.map((w,i)=><span key={i} style={{color:i===active?C.violet:C.white}}>{w.text}{' '}</span>) : sub}
    </div>
    <div style={{position:'absolute',inset:0,background:C.violet,opacity:flash,pointerEvents:'none'}}/>
  </AbsoluteFill>;
}

function Film({beats=planned,voiced=false}:Props) {
  const {fps}=useVideoConfig();
  let position=0;
  return <AbsoluteFill style={{background:C.black}}>
    <style>{css}</style>
    {beats.map((beat,index)=>{
      const from=position;
      const duration=Math.round(beat.seconds*fps);
      position+=duration;
      return <Sequence key={beat.mode} from={from} durationInFrames={duration}>
        <Shot beat={beat} index={index}/>
        <Audio src={staticFile('stories/curiosidade-celular/sons/'+(index===0||index===8?'impacto.wav':index===9?'placar.wav':'whoosh.wav'))} volume={voiced?.13:.24}/>
      </Sequence>;
    })}
    <Audio src={staticFile('stories/curiosidade-celular/sons/trilha-misterio.wav')} volume={voiced?.12:.34}/>
    {voiced&&<Audio src={staticFile('stories/curiosidade-celular/jonas.wav')}/>}
  </AbsoluteFill>;
}

registerRoot(()=> <Composition id="ClipoCelular" component={Film} width={1080} height={1920} fps={30} durationInFrames={1920}
  defaultProps={{} as Props} calculateMetadata={({props}: {props: Props})=>({durationInFrames:props.beats?.reduce((sum,b)=>sum+Math.round(b.seconds*30),0)??1920})}/>);
