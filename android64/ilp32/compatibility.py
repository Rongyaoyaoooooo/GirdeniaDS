"""Reviewed Clang compatibility changes, applied through a virtual filesystem.

The byte-matched decomp checkout remains untouched. Changes here must preserve
the observed cartridge layouts and be applied consistently to all native TUs.
"""
import hashlib
import json
import re
from pathlib import Path


def player_views(source):
    """Retain the exact lvalue type of each function's view of the same storage."""
    external = """gCamera gNextActorUpdateMask gGameMode gPrevReturnState gNumStageStars
        data_0209ee90 data_020a0e68 data_0209f49c data_0209f49e data_0209f4a0
        data_0209f4a6 data_0209f4ac""".split()
    owned = """data_ov002_0210e160 data_ov002_0210e3d8 data_ov002_0210e750
        data_ov002_0210eb88 data_ov002_0211073c data_ov002_0211075c
        data_ov002_02110804 data_ov002_02110884""".split()
    declarations = ['extern "C" {'] + [f'extern unsigned char {name}[];' for name in external]
    for name in owned:
        # Forward-declare the actual zero-initialized definition later in this TU.
        matches = re.findall(r'^(?!extern )[\w][^;{}\n]*\b'+name+r'\b[^;{}\n]*;', source, re.M)
        if len(matches) != 1:
            raise ValueError((name, matches))
        declarations.append('extern ' + matches[0])
    declarations.append('}')
    pattern = r'^    extern ([^;\n]*?\b('+'|'.join(external+owned)+r')\b[^;\n]*);'
    def view(match):
        name = match[2]
        typename = match[1].replace(name, '')
        return (f'    using View_{name} = {typename};\n'
                f'    auto &{name} = *reinterpret_cast<View_{name} *>(&::{name});')
    text = re.sub(pattern, view, source, flags=re.M)
    return text.replace('#include "cstd.h"', '#include "cstd.h"\n' + '\n'.join(declarations), 1)


def write_overlay(root: Path, build: Path):
    patches = {
        "src/Message.cpp": [
            ("data_0209d6f4 = sum + 3;\n    func_0201b6f8(0);",
             "data_0209d6f4 = sum + (*(const u8 *)sum == 0xfc ? 7 : 6);\n    func_0201b6f8(0);")],
        "src/game/actors/d_a_wanwan.cpp": [
            ("static_cast<dExtFrameCtrl_c &>(mAnmModel).Advance();\n}\n\n/* State 3 enter",
             "static_cast<dExtFrameCtrl_c &>(mAnmModel).Advance();\n    return 0;\n}\n\n/* State 3 enter"),
            ("    }\n}\n\n/* State 5 enter", "    }\n    return 0;\n}\n\n/* State 5 enter")],
        "src/game/actors/d_a_bombking.cpp": [
            ("int daBombking_c::TickThrown() {", "int daBombking_c::TickThrown() {\n    daPly_c *other;\n    short msg = 0;"),
            ("daPly_c *other = this->mTalkingPlayer;\n    if (other == 0) goto done;",
             "other = this->mTalkingPlayer;\n    if (other == 0) goto done;"),
            ("short msg = 0;\n    Sound::ChangeMusicVolume", "Sound::ChangeMusicVolume")],
        "src/runtime/actor/d_cap_enemy_arm9.cpp": [
            ("data_ov002_020ff028[mCapId]->Release();\n        return;",
             "data_ov002_020ff028[param % 3]->Release();\n        return 6;")],
        "src/engine/sound/Sound.cpp": [
            ("static int sLayer3Music = -1;", """static int sLayer3Music = -1;
extern int gCurrentMusicID;
extern "C" int sm64ds_current_score() {
    if (sLayer3Music >= 0) return sLayer3Music;
    if (sLayer2Music >= 0 && gCurrentMusicID == sLayer1Music) return sLayer2Music;
    return gCurrentMusicID;
}"""),
            ("bool PlaySub(unsigned int a, unsigned int b, unsigned int c, int d, bool e) {",
             """// Keep the original volume transition clock alive without a sound heap.
extern "C" void sm64ds_silent_mix_tick() {
    if (gSoundInitialized) return;
    ApproachLinear(gMusicVolume, (s32)sMusicVolumeTarget << 12, sVolumeRampStep);
    ApproachLinear(gSubVolume, (s32)sSubVolumeTarget << 12, sVolumeRampStep);
    if (!gSubVolume && !sSubVolumeTarget) gSubSoundID = -1;
}
bool PlaySub(unsigned int a, unsigned int b, unsigned int c, int d, bool e) {"""),
            ("if (!*(int *)&e)", "if (!e)"),
            ("if (x < 0 || *(int *)&e)", "if (x < 0 || e)"),
            ("void func_02011f7c(void *self) {\n    if (!func_0203d974())",
             "void func_02011f7c(void *self) {\n    if (gSoundInitialized && sSndHeap && !func_0203d974())"),
            ("int func_02011ee4(void *c) {",
             "int func_02011ee4(void *c) {\n    if (!gSoundInitialized || !sSndHeap) return 0;"),
            ("void *func_02011e94(int *out) {",
             "void *func_02011e94(int *out) {\n    if (!gSoundInitialized || !sSndHeap) { if (out) *out = 0; return 0; }"),
            ("void ResetPlayerVoiceGroup(void)\n{\n    if (func_0203d974() == 0)",
             "void ResetPlayerVoiceGroup(void)\n{\n    if (gSoundInitialized && sSndHeap && func_0203d974() == 0)")],
        "include/Koopa.h": [("struct daNknk_c : dEnemyBase_c {",
                             "struct daNknk_c : dEnemyBase_c {\n    daNknk_c() {}")],
        "include/daJango_c.h": [("struct daJango_c : dEnemyBase_c {",
                                "struct daJango_c : dEnemyBase_c {\n    daJango_c() {}")],
        "src/game/actors/d_a_mip.cpp": [
            ("extern int data_020a0e68[];", "extern Mtx43 data_020a0e68;"),
            ("extern int data_020a0e68;", "extern Mtx43 data_020a0e68;"),
            ("Matrix4x3_FromTranslation(data_020a0e68,", "Matrix4x3_FromTranslation(&data_020a0e68,"),
            ("*(Mtx43 *)data_020a0e68;", "data_020a0e68;")],
        "src/game/actors/d_a_obj_yajirusi.cpp": [
            ("if (r == 0)\n        return;\n    Kill();\n}", "if (r) Kill();\n    return 0;\n}")],
        "src/KuppaScript.cpp": [
            ("((daDemo_c *)demo)->RunCommand(command, first, last);",
             "((daDemo_c *)demo)->RunCommand(command, first, last);\n    return 1;"),
            ("#define KS_S16(v) (v), ((v) >> 8)",
             "#define KS_S16(v) ((u8)(v)), ((u8)((u16)(v) >> 8))"),
            ("#define KS_PTR(p) (u32) & (p) & 0xff, ((u32) & (p) >> 8) & 0xff, ((u32) & (p) >> 16) & 0xff, ((u32) & (p) >> 24) & 0xff",
             "#define KS_PTR(p) " + ", ".join(f"((u8)((u32)&(p) >> {shift}))" for shift in (0, 8, 16, 24)))],
        "src/game/actors/d_a_btn.cpp": [
            ('namespace vecret { extern "C" Vector3 func_ov079_02123d4c(void *thiz); }', ''),
            ('return vecret::func_ov079_02123d4c(this);',
             'Vector3 result; func_ov079_02123d4c(&result, this); return result;')],
        # d_bg_actor ignores both virtual results. Keep the int ABI and make
        # every path return after its original optional Kill() call.
        "src/game/actors/d_a_obj_block_l.cpp": [
            ("if (other.param1 != 2)\n            return;\n        Kill();\n        return;\n    }\n    Kill();\n}",
             "if (other.param1 != 2)\n            return 0;\n        Kill();\n        return 0;\n    }\n    Kill();\n    return 0;\n}"),
            ("int daObjBlockL_c::OnAttacked1(dActor_c &other) {\n    if (IsActorID(this, 0x11))\n        return;\n    Kill();\n}",
             "int daObjBlockL_c::OnAttacked1(dActor_c &other) {\n    if (!IsActorID(this, 0x11)) Kill();\n    return 0;\n}")],
        # Neither collision caller uses the result. Falling out of these int
        # methods lets Clang continue into the adjacent destructor on ARM64.
        "src/game/actors/d_a_obj_hatena_block.cpp": [
            ("    }\n}\n\n/* "+marker, "    }\n    return 0;\n}\n\n/* "+marker)
            for marker in ("Kicked: the same accept test", "dst = the block's position with Y raised")],
        "src/game/actors/d_a_demo.cpp": [
            (f"extern {kind} data_ov002_{symbol}[];", f'extern "C" {kind} data_ov002_{symbol}[];')
            for kind, symbol in (("StaffRollStep", "02110ebc"), ("StaffRollStep", "02110e4c"),
                                 ("StaffRollCue", "02110f34"))],
        "src/game/actors/d_a_coin.cpp": [
            ("extern int IDENTITY_MATRIX4X3[];", "extern Matrix4x3 IDENTITY_MATRIX4X3;"),
            ("mShadowMat = *(struct Matrix4x3 *)IDENTITY_MATRIX4X3;", "mShadowMat = IDENTITY_MATRIX4X3;"),
            ("extern char data_ov002_0210d9a8;", "extern void* data_ov002_0210d9a8;"),
            ("    typedef struct { void* sfp; void* bmd; } FileEntry;", ""),
            ("extern char *data_ov002_020ff06c[];", "extern CoinFileEntry *data_ov002_020ff06c[];"),
            ("extern char *data_ov002_020ff060[];", "extern CoinFileEntry *data_ov002_020ff060[];"),
            ("extern FileEntry* data_ov002_020ff06c[];", "extern CoinFileEntry *data_ov002_020ff06c[];"),
            ("extern FileEntry* data_ov002_020ff060[];", "extern CoinFileEntry *data_ov002_020ff060[];"),
            ('extern "C" int SublevelToLevel(int i);',
             'struct CoinFileEntry { void *sfp; void *bmd; };\nextern "C" int SublevelToLevel(int i);')],
        # Both star helpers have only side effects. All callers discard the result.
        "include/daStar_c.h": [
            ("volatile unsigned int CheckBounds();", "void CheckBounds();"),
            ("int MaybeAddStarMarker();", "void MaybeAddStarMarker();")],
        "src/game/actors/d_a_star.cpp": [
            ("volatile unsigned int daStar_c::CheckBounds()", "void daStar_c::CheckBounds()"),
            ("int daStar_c::MaybeAddStarMarker()", "void daStar_c::MaybeAddStarMarker()")],
        # Match both the row count and callback count before indexing.
        "src/game/actors/d_a_sound_obj.cpp": [
            ("if (param1 > 7)", "if (param1 >= 7)")],
        "src/game/actors/d_a_set_se.cpp": [
            ("param1 = soundID;", "if (soundID >= 11) return 0;\n    param1 = soundID;")],
        "src/game/player/d_a_ply_methods.cpp": [
            # Match delete[] with the game allocator and its ILP32 array cookie.
            ("mTrailPos = (Vector3 *)__cxa_vec_new(0x32, 0xc, 8, (void (*)(void *))func_0203d384,\n                                         (void (*)(void *))_ZN7Vector3D1Ev);",
             "mTrailPos = new Vector3[0x32];"),
            ("} else if (c != 0x22) {\n        goto ret0;", "} else if (c != 0x22) {\n        return 0;"),
            ("__builtin__clear((void *)mHeldObjQueue, 5 * sizeof(dActor_c *));",
             "__builtin_memset(mHeldObjQueue, 0, 5 * sizeof(dActor_c *));")],
        # Android starts from the mounted local cartridge. It cannot be a DS
        # wireless download-play child; eliminate that unavailable platform
        # boot path at its SDK capability query, leaving normal BOOT intact.
        "include/nitro/mb/mb.h": [
            ("return MB_GetMultiBootParam()->boot_type == MB_TYPE_MULTIBOOT;",
             "return 0; /* Native local-cartridge boot; no DS download-play child. */")],
        "include/nitro/os/context.h": [
            ("int OS_SaveContext(OSContext *);", "__attribute__((returns_twice)) int OS_SaveContext(OSContext *);"),
            ("void OS_LoadContext(OSContext *);", "__attribute__((noreturn)) void OS_LoadContext(OSContext *);")],
        # C++ puts class tags and typedefs in one namespace. A volatile alias
        # needs a distinct tag; the public typedef, widths and qualifiers stay.
        "include/nitro/os/spinLock.h": [
            ("typedef volatile struct OSLockWord {", "typedef volatile struct OSLockWordBody {")],
        "include/nitro/os/systemWork.h": [
            ("struct OSLockWord " + field, "struct OSLockWordBody " + field)
            for field in ("lock_VRAM_C", "lock_VRAM_D", "lock_WRAM_BLOCK0", "lock_WRAM_BLOCK1",
                          "lock_CARD", "lock_CARTRIDGE", "lock_INIT")],
        # mwccarm starts the char fields after a full bitfield allocation unit.
        # Pin that boundary explicitly under Clang, retaining the 0x4c assert.
        "include/file_struc.h": [
            ("    unsigned int free_buffer : 1;", "    unsigned int free_buffer : 1;\n    unsigned int : 0;")],
        # The definition and ROM export have C linkage; one header disagrees.
        "include/math/CalcLib.h": [
            ("short Vec3_VertAngle(const Vector3 *, const Vector3 *);",
             '#ifdef __cplusplus\nextern "C"\n#endif\nshort Vec3_VertAngle(const Vector3 *, const Vector3 *);')],
        "src/engine/view/d_camera.cpp": [
            ("ApproachVec3fAsymptotic((Vector3 *)dest, src, step, step, step);",
             "ApproachVec3fAsymptotic((Vector3 *)dest, src, step, step, step);\n    return 0;"),
            ("int slot4, slot8, slotc;", "int slot4, slot8 = 0, slotc;"),
            ("extern s16 Vec3_VertAngle(const Vector3 *v1, const Vector3 *v0);",
             'extern "C" s16 Vec3_VertAngle(const Vector3 *v1, const Vector3 *v0);')],
        "src/cstd4.cpp": [
            ("asm u32 func_0206dab4(u32 value, void *lock) { swp r0, r0, [r1]; bx lr }",
             "u32 func_0206dab4(u32 value, void *lock) { return __atomic_exchange_n((u32 *)lock, value, __ATOMIC_SEQ_CST); }"),
            ("asm { dcd 0xe7ffffff }", "__builtin_trap();")],
        # Only the ARM IRQ entry veneer changes; the SDK alarm queue, ordering,
        # cancellation and callback bodies are still compiled from source.
        "src/engine/os/OS_Alarm.cpp": [
            ("asm void OSi_AlarmHandler(void *arg) {\n    stmdb sp!, {lr}\n    bl OSi_ArrangeTimer\n    ldmia sp!, {lr}\n    bx lr\n}",
             "void OSi_AlarmHandler(void *arg) { OSi_ArrangeTimer(); }")],
        "src/unnamed/arm9/0206/func_02064fe8.c": [
            ("p = dst + 1;", "p = (char *)dst + 1;"),
            ("return q + 1 - dst;", "return q + 1 - (char *)dst;")],
    }
    # Platform audio replacements are declarations before optimization, so no
    # old hardware body can be inlined into a caller of the native boundary.
    for filename in ("audio_externalize.json", "message_externalize.json", "title_ique_patches.json", "title_text_externalize.json"):
        platform_patches = Path(__file__).with_name(filename)
        if platform_patches.exists():
            for source, replacements in json.loads(platform_patches.read_text(encoding="utf-8")).items():
                patches.setdefault(source, []).extend((row["before"], row["after"]) for row in replacements)
    # ASMC course titles have three 16-bit prefix glyphs. Courses 10-15
    # also start with a one-byte 0xfc spacer. Skip the full prefix in both
    # the pause/result renderer and DisplayText's castle entry (0x1b3).
    patches["src/Message.cpp"].extend([
        ("data_0209d6f4 = sum + 3;", "data_0209d6f4 = sum + (*(const u8 *)sum == 0xfc ? 7 : 6);"),
        ("data_0209d6f4 += 3;", "data_0209d6f4 += 6;"),
    ])
    import os
    if os.environ.get("RGDDS_DUAL_STICK") == "1":
        from dual_stick import add_patches
        add_patches(patches)
        # Clang otherwise inlines a non-returning defeat path into
        # the knocked state and can fall through into the next function.
        patches['src/game/actors/d_a_propeller_heyho.cpp'] = [
            ('    c->KillAndTrackInDeathTable();\n}', '    c->KillAndTrackInDeathTable();\n    return 1;\n}')]
        # Airborne side contact with the star carrier in Shifting Sand Land.
        # Require a real body hit, not proximity, a hat or a silver star.
        patches['src/game/actors/d_a_jango.cpp'] = [(
            '            if (BumpedUnderneathByPlayer(*pl) == 1 ||',
            """            const bool starContact = gCurrentSublevel == 0x10 &&
                mCarriedItem == CARRIES_STAR && mHeldActorID != 0 && mSilverStarFlag != 2 &&
                (fl & 0x400000) && pl->mIsAirborne && !pl->mIsVanish && !IsNoControl(pl);
            if (starContact || BumpedUnderneathByPlayer(*pl) == 1 ||""")]
        # Keep the one-shot end sentinel for ExecuteSpit, but sample
        # the final scale value instead of reading beyond the curve.
        patches['src/game/actors/d_a_krpa.cpp'] = [(
            '    return this->frames[this->cursor];',
            '    return frames[cursor < count ? cursor : count - 1];')]
        patches['include/daPropeller_Heyho_c.h'] = [('virtual ~daPropeller_Heyho_c()', 'daPropeller_Heyho_c() : mHomePos() {}\n    virtual ~daPropeller_Heyho_c()')]
        # The old ARM compiler forwarded r2. Clang needs the explicit flag argument.
        patches['src/game/actors/d_a_kpa.cpp'] = [(
            'int a;  /* deliberately never assigned: it is animFlags, still in r2 (see above) */',
            'const int a = animFlags;')]
        patches['src/game/actors/d_a_obj_fl_ukiyuka.cpp'] = [(
            '    InitResourcesFrom(&data_ov022_021140d4', '    return InitResourcesFrom(&data_ov022_021140d4')]
        patches['src/game/actors/d_a_mky.cpp'] = []
        patches['src/game/actors/d_a_kuri_king.cpp'] = [
            (end,end+'\n    return 0;') for end in (
                '    (c->*data_ov074_021230f8.entries[j].pmf[0])();',
                '    ApproachAngle(&this->mAngleY, (this->mDirection * 0x4500) + this->mWalkAngle, 0xa, 0x800, 0x10);')]

        patches['src/game/actors/d_a_ots.cpp'] = [
            ('int daOts_c::UpdateRunState()\n{\n}', 'int daOts_c::UpdateRunState()\n{\n    return 0;\n}')]
        patches['src/game/actors/d_a_donketu.cpp'] = [
            ('    InitResourcesCommon();', '    return InitResourcesCommon();')]
        patches['src/game/actors/d_a_obj_sm_lift.cpp'] = [(
            'int data_ov018_02112f48[4] = {0x53504c43, 0x00020008, 0x00000fc5, 0x000000ff};\nint data_ov018_02112f58[4] = {0x01000fc5, 0x000000ff, 0xffffffff, 0xffffffff};',
            'int data_ov018_02112f48[8] = {0x53504c43, 0x00020008, 0x00000fc5, 0x000000ff, 0x01000fc5, 0x000000ff, -1, -1};')]
        patches['src/game/actors/d_a_gmch.cpp'] = [
            ('extern int data_0209e650;', 'extern int data_0209e650[];'),
            ('RandomIntInternal(&data_0209e650)', 'RandomIntInternal(data_0209e650)')]
        patches['src/game/actors/d_a_pg_rcer.cpp'] = [(
            'clsn->GetWallResult()->surface.CopyNormalTo(wallNormal);\n    }\n}',
            'clsn->GetWallResult()->surface.CopyNormalTo(wallNormal);\n    }\n    return 0;\n}')]

        # These virtual handlers are called for side effects. Without a
        # return, clang leaves an unreachable terminator after the call,
        # which can fall straight into CleanupResources on AArch64.
        for unit, body in [
            ('bk_kabe', 'int daObjBk_Kabe_c::OnHitByCannonBlastedChar(dActor_c &other) {\n    Kill();\n}'),
            ('bk_botaosi', 'int daObjBk_Botaosi_c::OnAttacked2(dActor_c &other) {\n    HandleHit(&other);\n}'),
            ('tatefuda', 'int daObjTatefuda_c::OnAttacked1(dActor_c &other)\n{\n'
                         '    int isCode = (other.actorID == ACTOR_BOMBHEI);\n    if (isCode) {\n        Kill();\n    }\n}'),
        ]:
            patches.setdefault(f'src/game/actors/d_a_obj_{unit}.cpp', []).append(
                (body, body[:-1] + '    return 0;\n}'))
        # ROM matching leaves r0 unspecified. Clang can erase the whole
        # callback (including writes) if an int method falls off the end.
        for method in ('OnAttacked1', 'OnAttacked2', 'OnPushed',
                       'OnHitByCannonBlastedChar', 'OnHitFromUnderneath'):
            arg = 'pusher' if method == 'OnPushed' else 'attacker'
            body = f'int dActor_c::{method}(dActor_c &{arg})\n{{\n}}'
            patches.setdefault('src/runtime/actor/d_actor.cpp', []).append(
                (body, body[:-1] + '    return 0;\n}'))
        for unit, end, result in [
            ('bk_lift', '    mJustSteppedOn = 1;\n    mMove = 1;\n}', 1),
            ('fall_block', '    mShakeRequested = 1;\n}', 1),
            ('pushblock', '            mHorzSpeed = 0x4000;\n    }\n}', 0),
        ]:
            patches.setdefault(f'src/game/actors/d_a_obj_{unit}.cpp', []).append(
                (end, end[:-1] + f'    return {result};\n}}'))

        patches["src/ui/menus/unit020bd9e4.cpp"] = [
            ('int func_ov007_020be098(int idx) {', 'extern "C" int rg_menu_loop(int,int,int,int);\nint func_ov007_020be098(int idx) {'),
            ('void MenuSound_Destroy(void) {', 'void MenuSound_Destroy(void) {\n    rg_menu_loop(-1,0,0,0);'),
            ('if (data_ov007_02104bb8[i] == 0) {', 'if (data_ov007_02104bb8[i] == 0) {\n            rg_menu_loop(i,-1,0,0);'),
            ('if (data_ov007_02104bbc[idx].player == 0) {\n        func_ov007_020be098(idx);\n    }', 'if (idx == 0x38) rg_menu_loop(3,data_ov007_02103134[idx],127,0);'),
            ('if (data_ov007_02104bbc[0x35].player == 0) {', 'if (!rg_menu_loop(0,-2,0,0)) {'),
            ('NNS_SndPlayerSetVolume(handle, volume);\n    NNS_SndPlayerSetTrackPitch(handle, 0xf, -(((0x1000 - t) * 0x300) >> 12));', 'rg_menu_loop(0,data_ov007_02103134[0x35],volume,-(((0x1000 - t) * 0x300) >> 12));'),
            ('NNS_SndPlayerSetTrackModDepth(handle, 0xf, depth);\n    NNS_SndPlayerSetTrackModSpeed(handle, 0xf, speed);', 'rg_menu_loop(1,data_ov007_02103134[0x36],depth,speed);'),
            ('NNS_SndPlayerSetTempoRatio(handle, shift + 0x100);\n    NNS_SndPlayerSetTrackPitch(handle, 0xf, shift);', 'rg_menu_loop(2,data_ov007_02103134[0x37],127,shift);'),
            ('void func_ov007_020bde70(int idx, int arg) {', 'void func_ov007_020bde70(int idx, int arg) {\n    if (idx>=0x35 && idx<=0x38) rg_menu_loop(idx-0x35,-1,0,0);'),
            ('extern "C" void func_ov007_020bd9e4(int arg) {', 'extern "C" void func_ov007_020bd9e4(int arg) {\n    rg_menu_loop(-1,0,0,0);'),
        ]
    prepared = []
    for relative, replacements in patches.items():
        original = root / "decomp" / relative
        text = original.read_text(encoding="utf-8")
        if relative == "src/game/player/d_a_ply_methods.cpp":
            text = player_views(text)
        if relative.endswith('/d_a_mky.cpp'):
            # Keep every local animation handle declaration consistent with its definition.
            anim=r'(gMonkey\w+AnimationFile|data_ov030_02115cf0)'
            text=re.sub(r'extern (?:int |void \*|struct [SG] )'+anim+r'(?:\[\])?;',r'extern MkyAnimFilePtr \1;',text)
            text=re.sub(anim+r'(?:\.w\[1\]|\.b\b|\[1\])',r'\1.filePtr',text)
            text=text.replace('IsPlayingAnim(this, ', 'IsPlayingAnim(this, (int *)&')
            text=text.replace('extern "C" daMky_c::StateFunctions','daMky_c::StateFunctions')
            text=text.replace('extern char data_ov030_02115ddc[];', 'extern Vector3 monkeyOffsets[4];')
            text=text.replace('*(Vector3 *)(data_ov030_02115ddc + idx * 0xc)', 'monkeyOffsets[idx]')
            text=re.sub(r'MkyOff data_ov030_02115ddc[\s\S]*?02115e00\([^\n]+',
                'Vector3 monkeyOffsets[4]={{0x1c000,-0x42000,0x18000},{0x1c000,-0x28000,0x28000},{0x2b000,-0x42000,0x18000},{0x30000,-0x1e000,0x1e000}};',text)
        for before, after in replacements:
            if text.count(before) != 1:
                raise RuntimeError(f"Review changed compatibility anchor in {relative}")
            text = text.replace(before, after)
        prepared.append((relative, original, text))
    fingerprint = hashlib.sha256("\0".join(relative + "\0" + text for relative, _, text in prepared).encode()).hexdigest()
    output = build / "compat" / fingerprint[:16]
    output.mkdir(parents=True, exist_ok=True)
    roots, records = [], []
    def write_unchanged(path, contents):
        # Never rewrite files held open by another compilation. Different
        # compatibility versions live in distinct, immutable directories.
        encoded = contents.encode("utf-8")
        if not path.exists() or path.read_bytes() != encoded:
            path.write_bytes(encoded)
    for relative, original, text in prepared:
        generated = output / relative
        generated.parent.mkdir(parents=True, exist_ok=True)
        write_unchanged(generated, text)
        roots.append({"type": "file", "name": original.as_posix(),
                      "external-contents": generated.as_posix()})
        records.append({"source": relative, "original_sha256": hashlib.sha256(original.read_bytes()).hexdigest(),
                        "generated_sha256": hashlib.sha256(generated.read_bytes()).hexdigest()})
    overlay = output / "overlay.json"
    write_unchanged(overlay, json.dumps({"version": 0, "case-sensitive": False, "roots": roots}))
    write_unchanged(output / "manifest.json", json.dumps(records, indent=2))
    return overlay
