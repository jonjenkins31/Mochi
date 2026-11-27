import React,{useEffect,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import './theme.css';
import './style.css';
type AvatarState={clip_seq:number;clip:string;clip_started_at_ms:number;session:string;emotion:string;reaction:string;reaction_seq:number;gaze:[number,number];speaking:boolean;jaw:number};
type Conversation={activity:{name:string;phase:string;elapsed:number}[];approvals:{id:string;prompt:string}[];partial:string;latency:Record<string,number>;model:string;packVersion:string;workspace:string;configuration:string;dataDirectory:string;messages:{id:string;role:string;text:string;tools?:{name:string;ok:boolean}[]}[];status:string;error:string;speak:boolean;listen:boolean;switching:boolean;audioAvailable:[boolean,boolean]};
type Snapshot={avatar:AvatarState;conversation:Conversation;actions:string[]};
type Bridge={command:(json:string)=>void;changed:{connect:(fn:(json:string)=>void)=>void}};
declare global{interface Window{__TAURI__?:{core:{invoke:<T>(name:string,args?:Record<string,unknown>)=>Promise<T>}};qt:{webChannelTransport:unknown};QWebChannel:new(transport:unknown,callback:(channel:{objects:{mochi:Bridge}})=>void)=>unknown}}
let bridge:Bridge|undefined;let avatar:AvatarState|undefined;let performanceAudio:any;
const stored=(key:string,fallback:string)=>{try{return localStorage.getItem(key)??fallback;}catch{return fallback;}};
const volumeSetting=()=>{const value=Number(stored('mochi.effectsVolume','75'));return Number.isFinite(value)?Math.max(0,Math.min(100,value)):75;};
const remember=(key:string,value:string)=>{try{localStorage.setItem(key,value);}catch{}};
const send=(op:string,value?:unknown)=>{if(op==='stop')performanceAudio?.stop();bridge?.command(JSON.stringify({op,value}));};
function Stage(){
 const host=useRef<HTMLDivElement>(null);
 useEffect(()=>{let stopped=false,frame=0,stage:any;let previous=performance.now(),mood='',moodAt=0,reactionSeq=-1,reactionAt=0;
 const load=(path:string)=>import(/* @vite-ignore */path);
 Promise.all([load('/avatar/kin/renderer.js'),load('/avatar/kin/motion.js'),load('/avatar/kin/eyes.js'),load('/avatar/performances/mochi-scenes.js')]).then(([renderer,motion,eyes,clips])=>{
 if(stopped)return;stage=new renderer.AvatarStage(host.current,null,{label:'mochi'});stage.setCharacter('robot');stage.dust.visible=false;
 function draw(now:number){if(stopped)return;const dt=Math.min(.05,(now-previous)/1000);previous=now;const t=now/1000,s=avatar;
 if(s?.emotion!==mood){mood=s?.emotion||'neutral';moodAt=t;}
 if(s?.reaction_seq!==reactionSeq){reactionSeq=s?.reaction_seq??0;reactionAt=t;}
 const reaction=s?.reaction||'',duration=eyes.REACTIONS[reaction]?.duration||1;
 const clipIndex=['squint_wink','pong','sleep_bubble','tongue','anger','speedometer','scare','tired','hearts_kiss','yawn'].indexOf(s?.clip||'');
 stage.facePainter=clipIndex>=0?(ctx:any)=>clips.CLIPS[`cell_${Math.floor(clipIndex/2)}_${clipIndex%2}`].draw(ctx,Math.max(0,(Date.now()-(s?.clip_started_at_ms||0))/1000),{intensity:1,gazeX:s?.gaze?.[0]||0}):null;
 stage.update({...motion.STANCE,faceMood:Math.max(0,eyes.FACE_MOODS.indexOf(mood))/(eyes.FACE_MOODS.length-1),faceMoodAge:t-moodAt,faceEnergy:1,faceReaction:reaction?(Object.keys(eyes.REACTIONS).indexOf(reaction)+1)/Object.keys(eyes.REACTIONS).length:0,faceProgress:Math.min(1,(t-reactionAt)/duration),gazeX:s?.gaze?.[0]||0,gazeY:s?.gaze?.[1]||0,jaw:s?.speaking?s.jaw:0},dt,t);
 frame=requestAnimationFrame(draw);}
 frame=requestAnimationFrame(draw);
 }).catch(()=>{if(host.current)host.current.textContent='Avatar could not load. Rebuild the desktop assets.';});
 return()=>{stopped=true;cancelAnimationFrame(frame);stage?.dispose();};},[]);
 return <div className="stage" ref={host} aria-label="Mochi live 3D avatar"/>;
}
function App(){
 const [snapshot,setSnapshot]=useState<Snapshot>();const [text,setText]=useState('');const [action,setAction]=useState('joy');const end=useRef<HTMLDivElement>(null);const conversationKey=useRef('');
 const [effects,setEffects]=useState(stored('mochi.effects','on')!=='off');const [effectsVolume,setEffectsVolume]=useState(volumeSetting);const [audioError,setAudioError]=useState('');const [audioStatus,setAudioStatus]=useState('Click an expression to hear its sounds');
 const [connectionError,setConnectionError]=useState('');const [modelPath,setModelPath]=useState('');
 useEffect(()=>{
  let disposed=false;const load=(path:string)=>import(/* @vite-ignore */path);
  void load('/avatar/performance-audio.js').then(module=>{if(disposed)return;performanceAudio=new module.PerformanceAudio('/avatar/audio/',setAudioError,setAudioStatus);performanceAudio.setVolume(effectsVolume/100);performanceAudio.setEnabled(effects);performanceAudio.update(avatar);}).catch(e=>setAudioError(String(e)));
  return()=>{disposed=true;performanceAudio?.dispose();performanceAudio=undefined;};
 },[]);
 useEffect(()=>{
  let disposed=false,timer:ReturnType<typeof setTimeout>;let lastRevision:number|undefined;
  const receive=(raw:string)=>{if(disposed)return;const next=JSON.parse(raw);if(!next)return;lastRevision=next._revision;if(next.backend_error){setConnectionError(next.backend_error);performanceAudio?.stop();avatar=undefined;bridge=undefined;return;}if(!next.avatar)return;setConnectionError('');avatar=next.avatar;performanceAudio?.update(avatar);const key=JSON.stringify([next.conversation,next.actions]);if(key!==conversationKey.current){conversationKey.current=key;setSnapshot(next);}};
  if(window.__TAURI__){
   const invoke=window.__TAURI__.core.invoke;
   bridge={command:raw=>{void invoke('command',{raw}).catch(e=>setConnectionError(String(e)));},changed:{connect:()=>{}}};
   const poll=async()=>{try{receive(JSON.stringify(await invoke('snapshot',{lastRevision})));}catch(e){if(!disposed)setConnectionError(String(e));}if(!disposed)timer=setTimeout(poll,33);};void poll();
  }else if(window.qt){
   const connect=()=>new window.QWebChannel(window.qt.webChannelTransport,channel=>{if(disposed)return;bridge=channel.objects.mochi;bridge.changed.connect(receive);send('ready');});
   if(window.QWebChannel)connect();else{const script=document.createElement('script');script.src='qrc:///qtwebchannel/qwebchannel.js';script.onload=connect;document.head.appendChild(script);}
  }
  return()=>{disposed=true;clearTimeout(timer);bridge=undefined;};
 },[]);

 const c=snapshot?.conversation;useEffect(()=>end.current?.scrollIntoView({behavior:'smooth'}),[c?.messages.length,c?.approvals.length]);
 function submit(event:React.FormEvent){event.preventDefault();if(!text.trim()||!snapshot||connectionError||['thinking','loading','error'].includes(snapshot.conversation.status))return;send('send',text);setText('');}
 return <main className="app" onPointerDown={()=>void performanceAudio?.unlock()} onKeyDown={()=>void performanceAudio?.unlock()}><header><div className="identity"><span className="logo">m.</span><div><h1>Mochi</h1><p>Your little companion</p></div></div><div className="connection"><i className={snapshot?'online':''}/>{connectionError?'Service unavailable':snapshot?'Connected locally':'Connecting…'}</div><button className="stop" onClick={()=>send('stop')}>■ Stop</button></header>
 <div className="workspace"><section className="performance"><div className="stage-heading"><span>LIVE AVATAR</span><span>Mochi pack {c?.packVersion||'…'}</span></div><Stage/><div className="effects-controls"><button aria-pressed={effects} onClick={()=>{const enabled=!effects;setEffects(enabled);remember('mochi.effects',enabled?'on':'off');performanceAudio?.setEnabled(enabled);}}>{effects?'♫ Effects on':'♫ Effects muted'}</button><label>Effects {effectsVolume}%<input aria-label="Effects volume" type="range" min="0" max="100" value={effectsVolume} onChange={e=>{const value=Number(e.target.value);setEffectsVolume(value);remember('mochi.effectsVolume',String(value));performanceAudio?.setVolume(value/100);}}/></label><small aria-live="polite">{effects?audioStatus:'Muted'}</small></div>{audioError&&<p className="error" role="alert">{audioError}</p>}<div className="emotes">{[['hearts_kiss','♡ Hearts'],['squint_wink','⌁ Wink'],['pong','◒ Pong'],['yawn','☾ Yawn']].map(([id,label])=><button key={id} disabled={!snapshot} onClick={()=>send('expression',id)}>{label}</button>)}</div><div className="acting"><div><span className="eyebrow">A little expression</span><p>Give Mochi a moment to perform.</p></div><div className="action-row"><select aria-label="Expression" value={action} onChange={e=>setAction(e.target.value)}>{(snapshot?.actions||['joy']).map(a=><option key={a} value={a}>{a.replaceAll('_',' ')}</option>)}</select><button disabled={!snapshot} onClick={()=>send('expression',action)}>Perform ↗</button></div></div></section>
 <section className="conversation"><div className="chat-header"><h2>Conversation</h2><button className="new" onClick={()=>send('new')} disabled={c?.status==='loading'}>New</button><span className="status">{c?.status==='loading'?'Loading local model…':c?.status==='thinking'?'Working…':c?.status==='error'?'Needs attention':'Ready when you are'}</span></div><div className="messages" role="log" aria-live="polite">{!c?.messages.length&&<div className="welcome"><div className="spark">✦</div><h2>A small hello goes a long way.</h2><p>Talk with Mochi, ask for an expression, or simply enjoy a little company.</p></div>}{c?.messages.map(m=><article className={'message '+m.role} key={m.id}><label>{m.role==='you'?'YOU':'MOCHI'}</label><p>{m.text}</p>{m.role==='mochi'&&m.tools&&<small>{m.tools.length?m.tools.map(t=>`${t.ok?'✓':'✕'} ${t.name.replaceAll('_',' ')}`).join(' · '):'No tools used for this reply'}</small>}</article>)}{c?.partial&&<article className="message"><label>MOCHI · WRITING</label><p>{c.partial}</p></article>}{c&&c.activity.length>0&&<details className="work"><summary>Agent activity · {c.activity.length} updates</summary>{c.activity.slice(-12).map((a,i)=><p key={i}>{a.phase==='start'?'◌':a.phase==='error'?'✕':'✓'} {a.name.replaceAll('_',' ')} {a.phase==='start'?'…':a.elapsed.toFixed(2)+' s'}</p>)}</details>}{c?.approvals.map(a=><div className="approval" role="alert" key={a.id}><h3>Your approval is needed</h3><pre>{a.prompt}</pre><button onClick={()=>send('approval',{id:a.id,allow:false})}>Decline</button><button className="primary" onClick={()=>send('approval',{id:a.id,allow:true})}>Allow once</button></div>)}<div ref={end}/></div>
 {connectionError&&<p role="alert" className="error">{connectionError}</p>}{c?.error&&<p role="alert" className="error">{c.error}</p>}
 <details className="work setup"><summary>Setup &amp; diagnostics</summary><p>Local AI model: use a complete Qwen3-compatible GGUF file. Save its full path, then close and reopen Mochi. Model weights are separate from the app.</p><label htmlFor="model-path">Local GGUF model path</label><input id="model-path" value={modelPath} onChange={e=>setModelPath(e.target.value)} placeholder="/Users/you/Models/model.gguf" maxLength={4096}/><button disabled={!modelPath.trim()||!c||!!connectionError||c.switching||['loading','thinking'].includes(c.status)} onClick={()=>send('model_path',modelPath)}>Save model for next launch</button><p>Microphone starts off. Voice and hearing may need their first model download; keep this window open while they load.</p><p>Settings: {c?.configuration||'Connecting…'}</p><p>Logs and saved data: {c?.dataDirectory||'Connecting…'}</p><p>App 5.3.0-rc.4 · Avatar {c?.packVersion||'…'} · macOS Apple Silicon testing candidate</p><p>If the service stops, close and reopen Mochi. When reporting a problem, include the steps, status message and app version; review logs before sharing.</p></details><div className="audio"><button className={c?.listen?'active':''} disabled={!c?.audioAvailable[0]||c?.switching} aria-pressed={!!c?.listen} onClick={()=>send('listen',!c?.listen)}>◉ {c?.listen?'Listening':'Microphone off'}</button><button className={c?.speak?'active':''} disabled={!c?.audioAvailable[1]||c?.switching} aria-pressed={!!c?.speak} onClick={()=>send('speak',!c?.speak)}>♪ {c?.speak?'Speech on':'Speech off'}</button>{c?.switching&&<small>Updating audio…</small>}</div>
 <form onSubmit={submit}><input aria-label="Message Mochi" placeholder="Say something to Mochi…" maxLength={8000} value={text} onChange={e=>setText(e.target.value)}/><button className="primary" disabled={!snapshot||!!connectionError||!text.trim()||['thinking','loading','error'].includes(c?.status||'')}>Send ↑</button></form><div className="privacy">{c?.model||'Local companion'} · {c?.latency.reply_ms!==undefined?`Reply ${(c.latency.reply_ms/1000).toFixed(2)}s`:'Microphone starts off'}{c?.latency.speech_ms!==undefined?` · Voice ${(c.latency.speech_ms/1000).toFixed(2)}s`:''}</div></section></div></main>;
}
createRoot(document.getElementById('root')!).render(<App/>);
