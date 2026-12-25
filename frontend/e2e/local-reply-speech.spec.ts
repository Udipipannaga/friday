import { test, expect } from '@playwright/test';

test('local speech is manual or explicit new-reply opt-in, never old-history autoplay', async ({page}) => {
  test.setTimeout(60000);
  const spoken: string[] = [];
  let incomplete = false;
  type Msg = {id:string;role:string;text:string};
  type Job = {id:string;goal:string;kind:string;status:string;stage:string;partial:string;error:string;attempts:number;created:number};
  type Chat = {id:string;title:string;messages:Msg[];jobs:Job[];readyAt:number};
  const conversations: Chat[] = [
    {id:'a',title:'Synthetic history A',messages:[{id:'a-old',role:'assistant',text:'Old fixture answer A.'}],jobs:[],readyAt:0},
    {id:'b',title:'Synthetic history B',messages:[{id:'b-old',role:'assistant',text:'Old fixture answer B.'}],jobs:[],readyAt:0},
  ];
  const wav = Buffer.alloc(44+3200);
  wav.write('RIFF',0);wav.writeUInt32LE(wav.length-8,4);wav.write('WAVEfmt ',8);wav.writeUInt32LE(16,16);
  wav.writeUInt16LE(1,20);wav.writeUInt16LE(1,22);wav.writeUInt32LE(16000,24);wav.writeUInt32LE(32000,28);
  wav.writeUInt16LE(2,32);wav.writeUInt16LE(16,34);wav.write('data',36);wav.writeUInt32LE(3200,40);
  await page.addInitScript(() => {
    // Mock playback; absolutely no actual speakers, devices or microphone are used.
    let plays = 0;
    Object.defineProperty(window, '__voicePlayCount', {get: () => plays});
    class FakeAudio extends EventTarget {
      src='';preload=''; private timer=0;
      play(){plays++;this.timer=window.setTimeout(()=>this.dispatchEvent(new Event('ended')),50);return Promise.resolve();}
      pause(){window.clearTimeout(this.timer);}
      removeAttribute(){this.src='';}
      load(){}
    }
    Object.defineProperty(window,'Audio',{value:FakeAudio});
  });
  await page.route('**/api/**',async route => {
    const request=route.request();const path=new URL(request.url()).pathname;const method=request.method();
    const json=(data:unknown)=>route.fulfill({json:data});
    if(path==='/api/me')return json({is_owner:true,email:'synthetic@example.invalid',jobs_today:0,daily_job_limit:30});
    if(path==='/api/conversations'&&method==='GET')return json(conversations.map(({id,title})=>({id,title})));
    if(path==='/api/conversations'&&method==='POST'){
      const id='new';conversations.push({id,title:'Synthetic new chat',messages:[],jobs:[],readyAt:0});return json({id,title:'Synthetic new chat'});
    }
    if(path==='/api/projects'||path==='/api/access')return json([]);
    if(path==='/api/status')return json({chat_configured:true,research_configured:false,source_research_configured:false,model:'fixture',provider:'local',missing:[],capabilities:{}});
    if(path==='/api/voice/local/status')return json({configured:true});
    if(path==='/api/openultron/voice/status')return json({enabled:true,available:true});
    if(path==='/api/openultron/voice/speak'){
      spoken.push(request.postDataJSON().text);
      if(incomplete){await new Promise(resolve=>setTimeout(resolve,1000));}
      await route.fulfill({contentType:'audio/wav',body:wav}).catch(()=>{});
      return;
    }
    const match=/^\/api\/conversations\/([^/]+)(\/messages)?$/.exec(path);
    if(match){
      const chat=conversations.find(c=>c.id===match[1]);
      if(!chat)return route.fulfill({status:404,json:{detail:'fixture chat absent'}});
      if(method==='POST'){
        const text=request.postDataJSON().text;
        const job:Job={id:chat.id+'-job',goal:text,kind:'chat',status:'queued',stage:'plan',partial:'',error:'',attempts:0,created:Date.now()/1000};
        chat.jobs=[job];chat.messages.push({id:job.id+'-user',role:'user',text});chat.readyAt=Date.now()+250;
        return json(job);
      }
      if(chat.jobs[0]?.status==='queued'&&Date.now()>=chat.readyAt){
        chat.jobs[0].status='succeeded';chat.jobs[0].stage='complete';
        chat.messages.push({id:chat.jobs[0].id+'-reply',role:'assistant',text:'New fixture completed reply.'});
      }
      return json({id:chat.id,title:chat.title,messages:chat.messages,jobs:chat.jobs});
    }
    return route.fulfill({status:404,json:{detail:'Unknown synthetic API route'}});
  });
  await page.setViewportSize({width:1440,height:1080});
  await page.goto('/');
  await page.getByRole('button',{name:'Synthetic history A',exact:true}).press('Enter');
  const auto=page.getByLabel('Speak new replies automatically');
  await expect(auto).toBeEnabled();await expect(auto).not.toBeChecked();
  const speak=page.getByRole('button',{name:'Speak this FRIDAY reply locally'});
  await expect(speak).toBeEnabled();
  await page.waitForTimeout(400);expect(spoken).toEqual([]);
  await speak.click();
  await expect.poll(()=>spoken.length).toBe(1);
  expect(spoken[0]).toBe('Old fixture answer A.');
  await expect(page.getByRole('status').filter({hasText:'Local voice finished.'})).toBeVisible();
  await auto.check();
  await page.getByRole('button',{name:'Synthetic history B',exact:true}).press('Enter');
  await expect(page.getByText('Old fixture answer B.')).toBeVisible();
  await page.waitForTimeout(500);expect(spoken).toHaveLength(1);
  await page.getByLabel('Message FRIDAY').fill('Synthetic new message');
  await page.getByLabel('Message FRIDAY').press('Enter');
  await expect(page.getByText('New fixture completed reply.')).toBeVisible();
  await expect.poll(()=>spoken.length).toBe(2);
  expect(spoken[1]).toBe('New fixture completed reply.');
  await page.waitForTimeout(1400);expect(spoken).toHaveLength(2);
  // The first reply of a genuinely new conversation is spoken too.
  await page.locator('.new-chat').press('Enter');
  await page.getByLabel('Message FRIDAY').fill('First message in new chat');
  await page.getByLabel('Message FRIDAY').press('Enter');
  await expect(page.getByText('New fixture completed reply.')).toBeVisible();
  await expect.poll(()=>spoken.length).toBe(3);
  await expect(page.getByRole('status').filter({hasText:'Local voice finished.'})).toBeVisible();
  // Stop while fetching: invalidation prevents late response from ever playing.
  incomplete=true;
  await page.getByRole('button',{name:'Speak this FRIDAY reply locally'}).click();
  await expect.poll(()=>spoken.length).toBe(4);
  await page.getByRole('button',{name:'Stop voice',exact:true}).click();
  await page.waitForTimeout(1200);
  expect(await page.evaluate(() => (window as unknown as {__voicePlayCount:number}).__voicePlayCount)).toBe(3);
  await expect(page.getByRole('status').filter({hasText:'Voice stopped.'})).toBeVisible();
});
