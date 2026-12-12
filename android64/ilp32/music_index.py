"""Resolve supported SSEQ scores against the verified private ASMC SDAT."""
from compile import BUILD

def score(seq):
    seq.parse()
    events = seq.events
    offsets = {id(e): i for i, e in enumerate(events)}
    tracks = [0]
    spans = set()
    notes = []
    tempo = {}
    master = 127
    for start in tracks:
        pc, tick, volume, program, wait = start, 0, 127, 0, True
        stack, seen = [], {}
        for _ in range(65536):
            if not stack:
                seen[pc] = tick
            e = events[pc]
            pc += 1
            op = e.type
            if op is not None and op < 128:
                notes.append((tick, e.duration, program, op, volume * e.velocity))
                if wait:
                    tick += e.duration
            elif op == 0x80:
                tick += e.duration
            elif op == 0x81:
                program = e.instrumentID
            elif op == 0x93:
                assert len(tracks) < 16
                tracks.append(offsets[id(e.firstEvent)])
            elif op == 0x95:
                assert len(stack) < 8
                stack.append(pc)
                pc = offsets[id(e.destination)]
            elif op == 0xfd:
                pc = stack.pop()
            elif op == 0x94:
                dest = offsets[id(e.destination)]
                assert not stack and seen[dest] < tick
                spans.add((seen[dest], tick))
                break
            elif op == 0xff:
                break
            elif op == 0xc1:
                volume = e.value
            elif op == 0xc2:
                master = e.value
            elif op == 0xc7:
                wait = bool(e.value)
            elif op == 0xe1:
                assert e.value>0 and tempo.setdefault(tick,e.value)==e.value
            elif op not in (0xfe, 0xc0, 0xc4, 0xc5, 0xc6, 0xca):
                raise ValueError(e)
        else:
            raise ValueError("Unbounded score")
    if len(spans)>1:
        raise ValueError(spans)
    loop, end = next(iter(spans), (0,0))
    changes=sorted(tempo.items())
    def clock(t):
        previous, bpm, samples = 0, 120, 0
        for when, rate in changes:
            if when>t: break
            samples+=(when-previous)*30000/bpm
            previous,bpm=when,rate
        return round(samples+(t-previous)*30000/bpm)
    return clock(loop), clock(end), [(clock(t), clock(t+d)-clock(t), p, k,
        round(v * master * seq.volume / 127**3)) for t,d,p,k,v in sorted(notes)]

def generate_music(raw, s):
    offsets, entries, songs = {}, [], []
    for song in (22,25,26,27,28,29,30,31,32,33,34,35,36,38,39,40,41,42,44,45,55,56,57,58,65,70,71,79,80):
        seq = s.sequences[song][1]
        bank = s.banks[seq.bankID][1]
        loop, end, notes = score(seq)
        start = len(entries)
        for tick,duration,prog,key,vel in notes:
            inst = bank.instruments[prog]
            if hasattr(inst, 'regions'):
                note = next(r.noteDefinition for r in inst.regions if key<=r.lastPitch)
            elif hasattr(inst, 'firstPitch'):
                assert key>=inst.firstPitch
                note = inst.noteDefinitions[key-inst.firstPitch]
            else:
                note = inst.noteDefinition
            assert int(note.type)==1
            arc = bank.waveArchiveIDs[note.waveArchiveIDID]
            wave = s.waveArchives[arc][1].waves[note.waveID]
            pair = arc,note.waveID
            if pair not in offsets:
                offsets[pair] = raw.find(wave.data)
                assert offsets[pair]>=0
            rate = round(wave.sampleRate*2**((key-note.pitch)/12))
            fmt = int(wave.waveType)
            assert fmt in (1,2) and len(wave.data)>=8 and 0<rate<192000
            repeat = 0
            if wave.isLooped:
                repeat = wave.loopOffset*2 if fmt==1 else (wave.loopOffset-1)*8+1
                assert 0<repeat<(len(wave.data)//2 if fmt==1 else (len(wave.data)-4)*2+1)
            entries.append((song,repeat,prog,tick,duration,offsets[pair],len(wave.data),fmt,rate,vel))
        songs.append((song,start,len(entries),loop,end))
    def rows(items):
        return ''.join('  {'+','.join(map(str,row))+'},\n' for row in items)
    (BUILD/'music-index.h').write_text('static const Effect score[] = {\n'+rows(entries)+
        '};\nstatic const Song songs[] = {\n'+rows(songs)+'};\n')
    print("music",songs,len(offsets))
