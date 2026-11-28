const pptxgen = require('pptxgenjs');
const pptx = new pptxgen();
pptx.layout = 'LAYOUT_WIDE';
pptx.author = 'Sharif Hossain Sarkar';
pptx.subject = 'RISA Growth APM Assignment - Challenge A: Attendee Growth';
pptx.title = 'CampusFest Growth Strategy';
pptx.company = 'CampusFest Growth Center';
pptx.lang = 'en-IN';
pptx.theme = { headFontFace: 'Lato', bodyFontFace: 'Lato', lang: 'en-IN' };
pptx.defineSlideMaster({
  title: 'MASTER',
  background: { color: 'F4F7FB' },
  objects: [
    { rect: { x:0, y:0, w:13.333, h:0.07, line:{color:'315D96',transparency:100}, fill:{color:'315D96'} } },
  ],
  slideNumber: { x:12.45, y:7.12, w:0.35, h:0.18, color:'8996A8', fontFace:'Lato', fontSize:8, align:'right', margin:0 }
});
const C = {navy:'142440', navy2:'1A3154', blue:'315D96', blue2:'EAF1F9', teal:'3799AC', mint:'DDF2EA', green:'237C60', amber:'B77922', amberBg:'FFF3DF', red:'B84E4E', redBg:'FCEDEC', white:'FFFFFF', bg:'F4F7FB', ink:'1C2B45', muted:'728097', muted2:'929DB0', line:'E3E9F0', pale:'F8FAFC', gold:'D49B4B' };
const S = pptx.ShapeType;
function rect(slide,x,y,w,h,fill='FFFFFF',line='FFFFFF',radius=.10,shadow=false){
  slide.addShape(S.roundRect,{x,y,w,h,rectRadius:radius,line:{color:line,width:line===fill?.2:.7,transparency:line===fill?100:0},fill:{color:fill},radius,shadow:shadow?{type:'outer',color:'8794A7',blur:2,angle:45,distance:1,opacity:.09}:undefined});
}
function txt(slide,text,x,y,w,h,size=10,color=C.ink,bold=false,opts={}){
  slide.addText(text,{x,y,w,h,fontFace:'Lato',fontSize:size,color,bold,margin:opts.margin??0,breakLine:false,fit:'shrink',valign:opts.valign||'mid',align:opts.align||'left',paraSpaceAfterPt:0,bullet:opts.bullet,italic:opts.italic||false,transparency:opts.transparency||0,charSpacing:opts.charSpacing||0,border:opts.border,hyperlink:opts.hyperlink,breakLineOnUnsupported:false});
}
function line(slide,x1,y1,x2,y2,color=C.line,width=.8){slide.addShape(S.line,{x:x1,y:y1,w:x2-x1,h:y2-y1,line:{color,width}})}
function pill(slide,label,x,y,w,fill=C.blue2,color=C.blue){rect(slide,x,y,w,.25,fill,fill,.07,false);txt(slide,label,x+.06,y+.015,w-.12,.21,7.2,color,true,{align:'center'});}
function header(slide,kicker,title,subtitle){
  txt(slide,'CAMPUSFEST 2027  /  ATTENDEE GROWTH',.58,.30,5.9,.18,8,C.blue,true,{charSpacing:1.1});
  txt(slide,kicker,.58,.57,6.0,.18,8,C.teal,true,{charSpacing:1.3});
  txt(slide,title,.58,.80,11.9,.38,22,C.navy,true);
  txt(slide,subtitle,.60,1.20,12.0,.22,9,C.muted,false);
}
function foot(slide,text){line(slide,.55,7.02,12.78,7.02,C.line,.7);txt(slide,text,.58,7.08,11.4,.16,7,C.muted2,false);}

// SLIDE 1 ------------------------------------------------------------------
{
 const slide=pptx.addSlide('MASTER');
 txt(slide,'RISA LABS  /  GROWTH APM ASSIGNMENT',.58,.30,6,.18,8,C.blue,true,{charSpacing:1.1});
 txt(slide,'Sharif Hossain Sarkar',9.55,.31,3.2,.18,9,C.navy,true,{align:'right'});
 txt(slide,'How high can we aim?',.58,.62,8.3,.48,27,C.navy,true);
 txt(slide,'Bengaluru turns a dense student market into a measurable, attendance-led growth engine.',.60,1.13,9.4,.25,10,C.muted,false);
 pill(slide,'CHALLENGE A  ·  ATTENDEE GROWTH',10.17,.83,2.55,C.navy,C.white);
 // hero metrics
 rect(slide,.58,1.58,5.9,.77,C.navy,C.navy,.12,true);
 txt(slide,'BASE CASE  /  ₹300K',.82,1.73,1.85,.16,8,'B7C8DE',true,{charSpacing:.7});
 txt(slide,'2,543',.82,1.90,1.72,.34,24,C.white,true);
 txt(slide,'campaign-attributed attendees',2.43,1.92,2.0,.18,8.2,'D6E0ED',false);
 txt(slide,'₹118 blended CPA',4.43,1.93,1.72,.18,9,'80D3B8',true,{align:'right'});
 rect(slide,6.66,1.58,6.08,.77,C.blue,C.blue,.12,true);
 txt(slide,'STRETCH  /  ₹415K',6.91,1.73,1.85,.16,8,'D6E4F5',true,{charSpacing:.7});
 txt(slide,'3,347',6.91,1.90,1.72,.34,24,C.white,true);
 txt(slide,'campaign-attributed attendees',8.53,1.92,2.0,.18,8.2,'E4ECF7',false);
 txt(slide,'₹124 blended CPA',10.53,1.93,1.92,.18,9,'BFEBDC',true,{align:'right'});
 // left city card
 rect(slide,.58,2.56,3.75,1.15,C.white,C.line,.10,true);
 pill(slide,'WHY BENGALURU',.78,2.72,1.30,C.blue2,C.blue);
 txt(slide,'A concentrated student market',.78,3.04,3.25,.20,12,C.navy,true);
 txt(slide,'AISHE 2023–24: 1,530 HEIs and 0.8m higher-ed enrolments in Bengaluru district. Club and creator reach is a planning hypothesis.',.78,3.28,3.24,.34,7.7,C.muted,false,{valign:'top'});
 // audience card
 rect(slide,.58,3.84,3.75,2.86,C.white,C.line,.10,true);
 txt(slide,'ADDRESSABLE AUDIENCE  /  PLANNING ASSUMPTIONS',.78,4.00,3.3,.18,7.5,C.blue,true,{charSpacing:.5});
 const aud=[['College clubs & societies','24k'],['Campus ambassadors','18k'],['Student referrals','5k'],['Creator-followed students','45k*'],['High-intent searchers','20k'],['Interest communities','30k'],['Paid social lookalike pool','250k†']];
 aud.forEach((a,i)=>{const yy=4.27+i*.30;if(i>0)line(slide,.78,yy-.03,4.10,yy-.03,'EEF1F5',.55);txt(slide,a[0],.80,yy,2.55,.17,8.1,C.muted,false);txt(slide,a[1],3.43,yy, .63,.17,9,C.navy,true,{align:'right'});});
 txt(slide,'* 90k gross creator followers × 50% overlap haircut.  † Platform audience is not unique people. All pools overlap; use as channel sizing, not additive reach.',.80,6.38,3.15,.22,6.4,C.muted2,false,{valign:'top'});
 // right funnel card
 rect(slide,4.53,2.56,8.21,3.18,C.white,C.line,.10,true);
 txt(slide,'FUNNEL MODEL  /  FROM PLATFORM COUNTS TO PEOPLE',4.77,2.72,4.9,.18,8,C.navy,true,{charSpacing:.65});
 pill(slide,'BASE',9.15,2.68,.76,C.blue2,C.blue);pill(slide,'STRETCH',10.00,2.68,.92,C.mint,C.green);
 const funnel=[['Platform-reported reach (non-unique)','751,026','1,004,260'],['Landing sessions','31,994','42,102'],['Identified first-touch people','4,316','5,750'],['Unique registration-start people','3,876','5,160'],['Registrations','3,664','4,850'],['Confirmed','3,333','4,401'],['Campaign-attributed verified attendees','2,543','3,347']];
 funnel.forEach((r,i)=>{const yy=3.05+i*.355; if(i>0)line(slide,4.77,yy-.04,12.47,yy-.04,'EEF1F5',.5);txt(slide,r[0],4.80,yy,4.15,.18,8.2,i===6?C.navy:C.muted,i===6);txt(slide,r[1],9.18,yy, .78,.18,8.8,C.navy,true,{align:'right'});txt(slide,r[2],10.20,yy,.82,.18,8.8,C.green,true,{align:'right'});});
 // capacity cards
 rect(slide,4.53,5.89,4.00,.81,'EEF4FA','DCE6F1',.10,false);
 txt(slide,'CAPACITY CHECK',4.73,6.02,1.5,.15,7.4,C.blue,true,{charSpacing:.7});
 txt(slide,'Per-day check (2025: peak day = 70% of unique attendees). Base ≈1,860/day vs 1,800 cap (+3%); stretch ≈2,420/day (+35%) needs a bigger venue or timed entry.',4.73,6.22,3.55,.30,7.1,C.muted,false,{valign:'top'});
 rect(slide,8.70,5.89,4.04,.81,'FFF6E7','F0E2C6',.10,false);
 txt(slide,'WHY THE TARGET IS CREDIBLE',8.91,6.02,2.3,.15,7.4,C.amber,true,{charSpacing:.55});
 txt(slide,'Shift spend to ₹69–81 CPA referral / college cohorts; fix 50% Paid Social / Creator show-up before scaling reach.',8.91,6.22,3.55,.30,7.2,C.muted,false,{valign:'top'});
 foot(slide,'2025 baseline: 1,925 campaign-attributed attendees + 125 separate walk-ins. 2027 figures are modeled, not actuals. Attribution = People.first_campaign_id; reach is non-unique.');
}

// SLIDE 2 ------------------------------------------------------------------
{
 const slide=pptx.addSlide('MASTER');
 header(slide,'PRIORITIZE  /  FIVE DISTINCT BETS','Put the budget behind attendance, not exposure.','Ranked with ICE = Impact × Confidence × Ease (each scored 1–10). The five contribution estimates are planning allocations, not causal uplift claims.');
 // bridge banner
 rect(slide,.58,1.57,12.16,.64,C.navy,C.navy,.10,true);
 txt(slide,'PORTFOLIO BRIDGE',.80,1.73,1.55,.16,7.6,'B5C7E0',true,{charSpacing:.7});
 txt(slide,'1,925',2.42,1.68,.90,.27,18,C.white,true);
 txt(slide,'2025 attributed',2.42,1.95,.90,.13,6.7,'A8B8D0',false);
 txt(slide,'+',3.45,1.72,.25,.20,16,'7FD1B5',true);
 txt(slide,'+840',3.83,1.68,.85,.27,18,C.white,true);
 txt(slide,'gross plan uplift',3.83,1.95,1.15,.13,6.7,'A8B8D0',false);
 txt(slide,'→',5.14,1.72,.30,.20,15,'7FD1B5',true);
 txt(slide,'2,765',5.55,1.68,.86,.27,18,C.white,true);
 txt(slide,'pre-overlap',5.55,1.95,.95,.13,6.7,'A8B8D0',false);
 txt(slide,'−221',7.03,1.68,.80,.27,18,'F1C27C',true);
 txt(slide,'8% portfolio reserve',7.03,1.95,1.32,.13,6.7,'A8B8D0',false);
 txt(slide,'=',8.52,1.72,.25,.20,16,'7FD1B5',true);
 txt(slide,'2,543',8.93,1.68,.86,.27,18,'87D8BA',true);
 txt(slide,'base forecast',8.93,1.95,1.0,.13,6.7,'C3E7D9',false);
 txt(slide,'₹300K total envelope',10.73,1.77,1.7,.18,9,'D9E5F3',true,{align:'right'});
 // card drawing
 const cards=[
  {n:'01',name:'Show-up engine',score:'576',inc:'+103',budget:'₹12k',owner:'Growth Ops / CRM',timeline:'2 WEEKS',why:'T-7 / T-2 / T-0 reminders, calendar-add + bring-a-friend pass for weak 50% show-up cohorts.',test:'Randomized reminder holdout; measure show-up, calendar-add and opt-out.',color:C.blue},
  {n:'02',name:'College club bundles',score:'448',inc:'+260',budget:'₹55k',owner:'Partnerships Lead',timeline:'3 WEEKS',why:'Group passes + club captains turn one trusted organizer into a cohort; 2025 CPA ₹81, show-up 86%.',test:'10 matched club partners vs 10 holdouts; measure verified attendees / partner CPA.',color:C.teal},
  {n:'03',name:'Student referral loop',score:'448',inc:'+210',budget:'₹35k',owner:'Referral Lead',timeline:'2–3 WEEKS',why:'Tiered team passes and unique invite codes exploit the 2025 ₹69 CPA, 79% show-up.',test:'Two reward variants; verify unique invitees, attendance and fraud rate.',color:C.green},
  {n:'04',name:'Budget + creator yield',score:'392',inc:'+205',budget:'₹15k',owner:'Growth Lead + Creator Manager',timeline:'2 WEEKS',why:'Shift marginal spend from paid / creator to partners and referrals; pay creators on verified outcomes.',test:'Two-week matched cohorts; track blended CPA, show-up and marginal CPA curve.',color:C.amber},
  {n:'05',name:'Waitlist recovery',score:'336',inc:'+62',budget:'₹3k',owner:'Lifecycle Lead',timeline:'1 WEEK',why:'Recover 300 records: 183 cancelled + 88 waitlisted + 29 interested; suppress every opt-out.',test:'Two-touch opt-in cohort; measure re-registration, verified attendance and opt-out.',color:'8D76A6'},
 ];
 const positions=[ [.58,2.43,3.87,1.87],[4.73,2.43,3.87,1.87],[8.88,2.43,3.87,1.87],[2.66,4.48,3.87,1.87],[6.81,4.48,3.87,1.87] ];
 cards.forEach((c,i)=>{const [x,y,w,h]=positions[i];rect(slide,x,y,w,h,C.white,C.line,.10,true);slide.addShape(S.rect,{x,y,w:.055,h,fill:{color:c.color},line:{color:c.color,transparency:100}});pill(slide,`#${c.n}  ICE ${c.score}`,x+.18,y+.16,1.05,C.blue2,C.blue);txt(slide,c.inc+' attendees',x+w-1.15,y+.16, .95,.18,9,c.color,true,{align:'right'});txt(slide,c.name,x+.18,y+.48,w-.36,.22,12,C.navy,true);txt(slide,`TEST BUDGET ${c.budget}  ·  OWNER ${c.owner}  ·  ${c.timeline}`,x+.18,y+.77,w-.35,.14,6.8,C.muted2,true,{charSpacing:.2});txt(slide,c.why,x+.18,y+.98,w-.36,.34,7.1,C.muted,false,{valign:'top'});txt(slide,'TEST  /  KPI',x+.18,y+1.39,.90,.13,6.8,c.color,true,{charSpacing:.6});txt(slide,c.test,x+.18,y+1.54,w-.36,.25,6.7,C.muted,false,{valign:'top'});});
 // bottom notes
 rect(slide,.58,6.56,12.16,.31,'EDF2F8','E1E8F1',.06,false);
 txt(slide,'BET SIZING: +840 gross is decomposed across ideas; the 8% reserve is applied once at portfolio level. The ₹120k test-budget slices are INCLUDED in the ₹300k base envelope.',.74,6.63,11.75,.15,7.2,C.navy,true);
 foot(slide,'Reject: broad paid-reach scale-up (₹274 CPA / 50% show-up / 12.2% opt-outs); macro influencer guarantees (₹337 CPA / 50% show-up / no creator-level data). Sponsor links to C03/C04/C07 are associations only.');
}

// SLIDE 3 ------------------------------------------------------------------
{
 const slide=pptx.addSlide('MASTER');
 header(slide,'OPERATE  /  MEASURE EARLY SIGNALS','Scale only when the leading indicators earn it.','Every trigger maps to a concrete intervention. Operational gates are monitored in Experiments; diagnostic thresholds are editable in Settings.');
 // table headers
 const x0=.58, y0=1.62, widths=[2.16,3.18,3.18,3.64], headers=['BET / OWNER','SCALE','CHANGE','STOP'];
 let xx=x0;
 headers.forEach((h,i)=>{rect(slide,xx,y0,widths[i]-.05,.35,i===0?C.navy:C.blue,i===0?C.navy:C.blue,.06,false);txt(slide,h,xx+.12,y0+.07,widths[i]-.28,.18,7.6,C.white,true,{charSpacing:.7});xx+=widths[i]});
 const rows=[
  {bet:'01  Show-up engine\nGrowth Ops',scale:'Paid / Creator show-up ≥65% AND opt-out ≤6%. Calendar-add ≥40%.',change:'Show-up <60% at T-2 OR calendar-add <40% → test shorter copy / resend timing.',stop:'Variant opt-out >12% OR no attendance lift after 2 cohorts → stop variant; retain service reminders only.'},
  {bet:'02  College bundles\nPartnerships Lead',scale:'CPA ≤₹100 AND registration→attendance ≥80%. Partner activation ≥70%.',change:'CPA ₹101–130 OR activation <70% → retrain captains; narrow to active clubs.',stop:'CPA >₹130 for 2 cohorts → stop low-performing partner cells.'},
  {bet:'03  Referral loop\nReferral Lead',scale:'CPA ≤₹90 AND show-up ≥75%.',change:'<0.25 verified referrals per eligible referrer → simplify invite + reward mechanic.',stop:'CPA >₹120 OR duplicate / fraud rate >5% → pause rewards and audit codes.'},
  {bet:'04  Budget + creator yield\nGrowth Lead',scale:'Blended CPA ≤₹125 AND controlled holdout lift ≥10%.',change:'Marginal CPA rises >30% after +50% spend → shift the next ₹10k to partner / referral cells.',stop:'Blended CPA >₹200 for 2 review windows → stop scale and renegotiate terms.'},
  {bet:'05  Waitlist recovery\nLifecycle Lead',scale:'≥10% of 300 eligible records recovered; show-up ≥70%; opt-out ≤4%.',change:'Recovery <5% after 2 touches → change value proposition / channel; no extra frequency.',stop:'Opt-out >5% → stop recovery. Suppress opted-out contacts immediately.'},
 ];
 const heights=[.76,.74,.74,.74,.76];let y=y0+.43;
 rows.forEach((r,idx)=>{let xx=x0;const h=heights[idx];rect(slide,xx,y,widths[0]-.05,h,idx%2?C.pale:C.white,C.line,.05,false);txt(slide,r.bet,xx+.12,y+.10,widths[0]-.28,h-.17,8.4,C.navy,true,{valign:'mid'});xx+=widths[0];
   [r.scale,r.change,r.stop].forEach((v,j)=>{const bg=j===0?'F0F8F4':j===1?'FFF8EB':'FFF2F0';const color=j===0?C.green:j===1?C.amber:C.red;rect(slide,xx,y,widths[j+1]-.05,h,bg,bg,.05,false);txt(slide,v,xx+.12,y+.09,widths[j+1]-.28,h-.15,7.65,color,j===0,{valign:'mid'});xx+=widths[j+1]});y+=h+.07;});
 // ops band
 rect(slide,.58,6.19,12.16,.70,C.navy,C.navy,.10,true);
 txt(slide,'THE CONTROL LOOP',.80,6.44,1.58,.16,7.4,'B8CBE3',true,{charSpacing:.8});
 const steps=[['01','Measure','Dashboard refreshes funnel, CPA, show-up, opt-out and capacity.'],['02','Diagnose','Bottleneck + campaign compare; AI trace shows tables and date range.'],['03','Decide','AI proposes scale / change / stop with evidence and stated assumptions.'],['04','Execute','User confirms tasks / plan changes; decision log records the why.']];
 const sx=[2.53,5.02,7.55,10.10];
 steps.forEach((a,i)=>{txt(slide,a[0],sx[i],6.34,.23,.14,7.5,'82D3B8',true);txt(slide,a[1],sx[i]+.29,6.34,.80,.15,8.2,C.white,true);txt(slide,a[2],sx[i]+.29,6.52,2.16,.26,6.6,'C3D0E1',false,{valign:'top'});});
 foot(slide,'Evidence limits: no college name, demographics, no-show reasons, per-creator attribution, ticket revenue or experiment randomization in the source. AI must state the missing field and nearest proxy.');
}

pptx.writeFile({fileName:require('path').join(__dirname,'CampusFest_Growth_Strategy.pptx')}).then(()=>console.log('Wrote 3-slide deck')).catch(e=>{console.error(e);process.exit(1)});
