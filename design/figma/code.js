// Run inside a blank Figma Design file. All content is illustrative.
async function build(){
 const ink="1b2140",purple="5545cc",navy="171a34",muted="616b86",soft="f0efff",white="ffffff",bg="f6f7fc";
 const regular={family:"Inter",style:"Regular"},bold={family:"Inter",style:"Bold"};
 await Promise.all([regular,bold].map(f=>figma.loadFontAsync(f)));
 const paint=h=>[{type:"SOLID",color:{r:parseInt(h.slice(0,2),16)/255,g:parseInt(h.slice(2,4),16)/255,b:parseInt(h.slice(4),16)/255}}];
 function box(parent,name,x,y,w,h,color=white,r=16,component=false){
 const n=component?figma.createComponent():figma.createFrame();
 parent.appendChild(n);n.name=name;n.resize(w,h);n.x=x;n.y=y;n.fills=paint(color);n.cornerRadius=r;
 return n;
 }
 function text(parent,str,x,y,size=16,color=ink,strong=false){
 const t=figma.createText();parent.appendChild(t);t.fontName=strong?bold:regular;t.fontSize=size;t.characters=str;t.x=x;t.y=y;t.name=str;t.fills=paint(color);return t;
 }
 const page=figma.createPage();page.name="RFPilot · Bid workspace";await figma.setCurrentPageAsync(page);
 const button=box(page,"Button / Primary",0,-120,188,48,purple,10,true);
 text(button,"New tender",22,14,16,white,true);
 function action(p,x,y,label){
 const a=button.createInstance();p.appendChild(a);a.x=x;a.y=y;a.findOne(n=>n.type==="TEXT").characters=label;
 }
 const nav=box(page,"Sidebar",1460,-120,222,900,navy,0,true);
 text(nav,"RFPilot",28,34,28,white,true);text(nav,"WORKSPACE",28,126,12,"abaacb",true);
 ["Overview","All bids","Knowledge base","AI activity"].forEach((v,i)=>text(nav,v,28,176+55*i,16,white));
 text(nav,"Sign out",28,824,16,white);
 const frames=[];
 function screen(name){
 const index=frames.length;
 const f=box(page,name,(index%3)*1480,980+Math.floor(index/3)*980,1400,900,bg,0);frames.push(f);
 const side=nav.createInstance();f.appendChild(side);side.x=0;side.y=0;
 text(f,"Workspace   /   "+name,286,36,16,muted);
 action(f,1148,21,name==="New tender"?"View bids":"+ New tender");
 text(f,"BID INTELLIGENCE",286,113,12,purple,true);text(f,name,286,142,38,ink,true);
 return f;
 }
 const overview=screen("Overview");
 ["All bids","Ready for review","Approved","Failed"].forEach((s,i)=>{
 const card=box(overview,s,286+i*266,220,252,116);
 text(card,["12","4","6","1"][i],22,16,32,ink,true);text(card,s,22,70,15,muted);
 });
 const next=box(overview,"Continue working",286,358,530,228,"302b69");
 text(next,"CONTINUE WORKING",26,26,12,"d8d3ff",true);
 text(next,"IT service management.pdf",26,66,26,white,true);
 text(next,"Ready for review",26,111,16,white);action(next,26,154,"Open analysis");
 const chart=box(overview,"Bid pipeline",836,358,500,228);text(chart,"Bid pipeline",24,22,20,ink,true);
 let start=0;
 [4,6,1,1].forEach((count,i)=>{
 const color=["6354da","0b9981","4896e5","dc7054"][i];
 const arc=figma.createEllipse();chart.appendChild(arc);arc.resize(135,135);arc.x=30;arc.y=66;arc.fills=paint(color);
 arc.arcData={startingAngle:start,endingAngle:start+count*Math.PI/6,innerRadius:.78};start+=count*Math.PI/6;
 box(chart,"Legend",210,66+i*33,10,10,color,5);text(chart,["Ready for review","Approved","Analyzing","Failed"][i],234,61+i*33,15);text(chart,String(count),450,61+i*33,15,ink,true);
 });
 text(chart,"12",80,117,27,ink,true);
 const recent=box(overview,"Recent bids",286,608,1050,238);text(recent,"Recent bids",26,24,21,ink,true);
 ["IT service management.pdf","Cloud migration.pdf","Support services.pdf"].forEach((s,i)=>{text(recent,s,28,78+i*48,16,ink,true);text(recent,["Ready for review","Approved","Analyzing"][i],810,78+i*48,15,purple)});
 const upload=screen("New tender");const drop=box(upload,"PDF drop zone",286,220,1050,440,white);
 text(drop,"Drop your tender PDF here",342,136,26,ink,true);text(drop,"PDF files up to 50 MB",427,195,16,muted);action(drop,431,248,"Browse files");
 const loading=screen("Analyzing your tender");
 const panel=box(loading,"Live progress",286,230,1050,480);const scan=box(panel,"Document scan",34,60,336,350,soft);
 box(scan,"PDF",91,48,154,202);for(let i=0;i<6;i++)box(scan,"Line",116,80+i*24,104,5,"c4bce9",2);
 box(scan,"Scanner",72,162,196,5,purple,2);text(scan,"00:37 elapsed",108,276,16,purple,true);
 ["Queue analysis","Plan searches","Check eligibility, scope, dates and risks","Verify evidence","Write the report","Save findings"].forEach((s,i)=>{
 box(panel,"Phase",34+i*165,24,157,6,i<2?"139e80":i===2?purple:"e9ebf4",3);
 text(panel,String(i+1)+"     "+s,434,93+i*52,18,i===2?purple:muted,i===2);
 });
 const report=screen("Bid analysis");const paper=box(report,"Review",286,225,1050,570);
 text(paper,"Report          Chat & compliance          Company & search",35,34,17,purple,true);
 text(paper,"Executive summary",36,116,28,ink,true);text(paper,"Review the required services and check supporting evidence.",36,170,18,muted);
 ["Eligibility","Technical requirements","Key dates","Risks"].forEach((s,i)=>text(paper,s,36,236+i*56,20,ink,true));action(paper,820,489,"Approve report");
 for(const create of [false,true]){
 const f=screen(create?"Create account":"Sign in");f.children.forEach(n=>n.remove());
 const cover=box(f,"Brand panel",0,0,640,900,navy,0);text(cover,"RFPilot",76,74,30,white,true);text(cover,"Know the tender.",74,326,51,white,true);text(cover,"Plan your bid.",74,395,51,"c3baff",true);
 text(f,create?"Create your account":"Welcome back",810,168,35,ink,true);
 const fields=create?["Full name","Email address","Password","Confirm password"]:["Email address","Password"];
 fields.forEach((s,i)=>{text(f,s,810,250+i*100,15,ink,true);box(f,s,810,280+i*100,420,50)});
 action(f,810,270+fields.length*100,create?"Create account":"Sign in");
 }
 figma.viewport.scrollAndZoomIntoView(frames);figma.closePlugin("Created six editable RFPilot screens");
}
build().catch(error=>figma.closePlugin(String(error)));
