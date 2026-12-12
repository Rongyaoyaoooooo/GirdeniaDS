"""Compile short SSAR event tracks to sample references, never embed sample bytes."""
from compile import BUILD
import json

def notes(data, start):
    # Bounded short tracks. Do not treat an unknown opcode as a note.
    pending=[(start,0)]
    tempo,events={},[]
    for track,origin in pending:
        at, ins, ticks, gain, shift, wait = track, 0, origin, 127, 0, True
        stack=[]
        def read(n=1):
            nonlocal at
            if at+n>len(data): raise ValueError("SSAR bounds")
            v=int.from_bytes(data[at:at+n],"little")
            at+=n
            return v
        def vlq():
            n=0
            for _ in range(4):
                c=read()
                n=(n<<7)|(c&127)
                if c<128: return n
            raise ValueError("VLQ")
        for _ in range(96):
            if ticks>1920: break
            op=read()
            if op<128:
                velocity,duration=read(),vlq()
                events.append((ins,op,shift,ticks,duration,velocity*gain//127))
                if wait: ticks+=duration
            elif op==128: ticks+=vlq()
            elif op==129: ins=vlq()&127
            elif op==0x93:
                read()
                other=read(3)
                if len(pending)<6 and (other,ticks) not in pending: pending.append((other,ticks))
            elif op in (0x94,0x95):
                dest=read(3)
                if op==0x95: stack.append(at)
                elif dest<at: break
                at=dest
            elif op==0xfd and stack: at=stack.pop()
            elif op==0xfe: read(2)
            elif 0xc0<=op<=0xd6:
                value=read()
                if op==0xc1: gain=value
                if op==0xc3: shift=value if value<128 else value-256
                if op==0xc7: wait=bool(value)
            elif op in (0xe0,0xe1,0xe3):
                value=read(2)
                if op==0xe1 and value: tempo[ticks]=value
            elif op==0xa0 and read() in (0xc4,0xc0,0xc1,0xc3):
                read(4)
            else: break

    # All tracks share one tempo map. A track opened after a rest starts
    # on its parent's tick, even when the tempo changes on that same tick.
    changes=sorted(tempo.items())
    def clock(t):
        last,bpm,result=0,120,0
        for at,rate in changes:
            if at>t: break
            result+=(at-last)*30000/bpm
            last,bpm=at,rate
        return round(result+(t-last)*30000/bpm)
    for ins,key,shift,t,d,v in sorted(events,key=lambda ev:(ev[3],-ev[5])):
        yield ins,key,shift,clock(t),clock(t+d)-clock(t),v

def generate_effects(rom):
    import ndspy.soundArchive
    raw=next(f for f in rom.files if f[:4]==b'SDAT')
    s=ndspy.soundArchive.SDAT(raw)
    from music_index import generate_music
    generate_music(raw,s)
    offsets={}
    entries=[]
    counts={}
    for arc,(_,archive) in enumerate(s.sequenceArchives):
        for index,(name,seq) in enumerate(archive.sequences):
            if not seq or seq.firstEventOffset is None: continue
            # Positional ambient loops are requested every frame. They need
            # persistent spatial voices, so never retrigger them as one-shots.
            if name and name.startswith('NCS_SE_SCL_'): continue
            # Scene effects select a resident bank at runtime.
            for bank_id in ([32,37,38,54,55] if seq.bankID==4 else [seq.bankID]):
                bank=s.banks[bank_id][1]
                if not bank: continue
                count=0
                seen=set()
                for program,key,shift,start,dur,vel in notes(archive.eventsData,seq.firstEventOffset):
                    if program>=len(bank.instruments) or count>=16: continue
                    instrument=bank.instruments[program]
                    if not instrument: continue
                    if hasattr(instrument,'regions'):
                        note=next((r.noteDefinition for r in instrument.regions if key<=r.lastPitch),None)
                    elif hasattr(instrument,'firstPitch'):
                        idx=key-instrument.firstPitch
                        if not 0<=idx<len(instrument.noteDefinitions): continue
                        note=instrument.noteDefinitions[idx]
                    else: note=instrument.noteDefinition
                    if not note or int(note.type)!=1 or note.waveArchiveIDID>=len(bank.waveArchiveIDs): continue
                    wa=bank.waveArchiveIDs[note.waveArchiveIDID]
                    if wa is None or note.waveID>=len(s.waveArchives[wa][1].waves): continue
                    wave=s.waveArchives[wa][1].waves[note.waveID]
                    if len(wave.data)<8 or int(wave.waveType) not in (1,2): continue
                    pair=(wa,note.waveID)
                    if name=='NCS_SE_VT_PEACH_LETTER':
                        # The one-shot mixer has no sequence tempo multiplier.
                        # Fit the six spoken phrases to the longest wave/rest
                        # ratio (1.176 s / 0.48 s) with a short gap, preserving
                        # their original pitch and pre-roll.
                        start=18000+(start-18000)*5//2
                        layer=(start,pair,key+shift-note.pitch)
                        if layer in seen: continue
                        seen.add(layer)
                    if pair not in offsets:
                        offsets[pair]=raw.find(wave.data)
                        if offsets[pair]<0: raise ValueError(pair)
                    rate=round(wave.sampleRate*2**((key+shift-note.pitch)/12))
                    if not 500<=rate<=128000: continue
                    length=dur if dur and (wave.isLooped or note.release<126) else 0
                    entries.append((arc,index,bank_id if seq.bankID==4 else 0,start,length,
                        offsets[pair],len(wave.data),int(wave.waveType),rate,vel*seq.volume//127))
                    count+=1
                if count: counts[f'{arc}/{index}/{bank_id}']=count
    (BUILD/'effect-index.h').write_text('static const Effect effects[] = {\n'+
        ''.join('  {'+','.join(map(str,e))+'},\n' for e in entries)+'};\n')
    (BUILD/'effect-index.json').write_text(json.dumps(dict(samples=len(offsets),notes=len(entries),effects=counts)))
    print('effect index',len(entries),len(counts),len(offsets))
