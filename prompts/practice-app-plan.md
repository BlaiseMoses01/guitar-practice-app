# Guitar Practice App/MCP Prompt 1 (My thoughts on initial approach)

## Overview

I need an app/ MCP server that I can pair with Claude code to enable me to control different interfaces I use to practice and play guitar without breaking my immersion or me having to take my hands of the instrument

## Key features/ Core deliverables: 

1) Voice controlled , and should be always on with a wake word , the whole point of this tool is so that Claude can control the videos and other practice tools without me having to take my hands off the guitar
2) ability to open a saved video , mark timestamps via voice and a keyword , i.e "Claude, save timestamp 0:15 as intro solo start" and later on , "Claude , play from the intro solo" 
3) Ability to loop would be really cool , i.e " Claude loop over the intro solo from start to finish 3 times" 
4) Ability to control speed would also be nice,  i.e "Claude ,play intro solo start to finish at 0.5x" or just generally , "change playback to 0.75x please". 
5) I'd also like a separate, detached from the video player/browser instance metronome that I could have played at a desired tempo , i.e "Claude , start a metronome at 50bpm" it would also be nice if I could control time signature " make it 4/4 , 3/2 , etc. 
6) Volume control would also be really cool , but not sure the constraints here, should be able to manipulate the volume the same way as the playback speed , whatever that method may be. 

## Constraints/Requirements

1) youtube doesn't offer a playback speed option , or looping sections via the url injection flags the way we can do the autoplay and time seeking , so we we'll need a more clever appraoch. Now we could use playwright mcp or even scripts , but I worry we might get flagged as bots. It might be better to use a chrome extension , but I am open to ideas here. 

2) This tool will use Claude Code as the orchestrator acting off of my voice commands and calling tools to achieve the desired tasks. So an MCP/CLI combo is prob the best core architecture ,but also flexible here. 

3) we should be able to chain tooling and commands well eventually, i.e "loop over intro solo 3 times start to finish , and set playback speed from 0.5 , 0.75, 1.0 on each run". 

4) users should be able to simply give Claude a url and be like "save this one " and it adds it into the local db of saved vids/bakcing tracks under a title they specify . We can expect this one will probably be manual entry , I doubt this would work well voice controlled. 

5) the solution has to be always on , wake word controlled. User should not have to touch the keyboard or mouse to achieve anything. 


## Architecture/ Stack Decisions 

Ultimately , I give you a lot of freedom here as I am the only stakeholder, its a local tool , and I only care if it works. But here are my thoughts :

1) Sqlite is plenty for the DB , no need to involve any cloud providers etc for this
2) Remember that Claude will be the orchestrator most likely , so this should be agent friendly , I think an MCP/CLI makes sense there
3) I also added playwright mcp so you have that at your disposal for designing the agent's workflow
4) Be very conscious of bot detection and other things like that , we need to be safe and not get ip banned lol. This is why im a bit skeptical about using playwright a lot , a chrome extension and DOM manip might be optimal but tbh idk , im a playwright guy.

## Youtube URL flags 

1) *autoplay* = `?autoplay=1` - this should be appended to the end of the full url, it configures the video to play automatically when the page loads

2) *timestamp* = `&t=2m30s (minutes, seconds format) or &t=150 (seconds format)`