"""RG DDS gameplay-only changes, applied to the ILP32 units at link time."""

def add_patches(patches):
    stage = patches.setdefault("src/game/stages/d_s_stage_methods.cpp", [])
    stage.extend([
        ("void dScStage_c::CheckInput() {", """extern "C" int rg_axis(int);
extern "C" void rg_used_stick();
extern "C" int rg_gameplay_keys(unsigned pressed);
static u32 rgPlayerButtons(u32 keys) {
    // Swap A/B and L/R before the DS button table. Reserve Up/Down for zoom.
    return (keys & ~0x3c3u) | ((keys & 0x101u) << 1) | ((keys & 0x202u) >> 1);
}
void dScStage_c::CheckInput() {"""),
        ("        u32 pressed = data_020a0e58[playerIndex].pressed;", """        u32 pressed = data_020a0e58[playerIndex].pressed;
        if (!playerIndex && !isVsMode && rg_gameplay_keys(pressed)) {
            held = rgPlayerButtons(held);
            pressed = rgPlayerButtons(pressed);
        }"""),
        ("directionButtons = data_020a0e58[playerIndex].held & 0xf0;",
         "directionButtons = held & 0xf0;"),
        ("        playerInputState++;\n        playerIndex++;\n        control++;", """        // Use the same signed Q12 axes and polar coordinates as the DS
        // virtual stick. Never generate a touch on the map or change touch origins.
        if (playerIndex == 0 && !isVsMode && !gRunningKuppaScript && !touched &&
            rg_axis(0) && rg_axis(3)) {
            control->nx = rg_axis(1);
            control->ny = rg_axis(2);
            control->mag = rg_axis(3);
            control->ang = cstd::atan2(control->nx, control->ny);
            control->touching = 1; // player uses the analog speed curve
            rg_used_stick(); // suppress only this frame's virtual touch indicator
        }
        playerInputState++;
        playerIndex++;
        control++;""")
    ])
    # A physical stick uses the player's variable speed path without drawing
    # the touchscreen thumb circle over the map. Real stylus input still wins.
    patches.setdefault("src/ui/hud/d_map.cpp", []).extend([
        ("s32 dMap_c::Behavior()", 'extern "C" int rg_hide_circle();\ns32 dMap_c::Behavior()'),
        ("u8 v = data_0209f498[gActivePlayerSlot].touching;",
         "u8 v = rg_hide_circle() ? 0 : data_0209f498[gActivePlayerSlot].touching;")
    ])
    # Reuse the game's X-key handlers, restrictions and sounds. DS indexes
    # the three views in cycle order (normal=0, distant=1, look=2).
    patches.setdefault("src/game/player/d_a_ply_methods.cpp", []).extend([
        ("int daPly_c::Behavior() {", 'extern "C" void rg_pile_recovery(int,int,int,int);\nint daPly_c::Behavior() {'),
        ("""    func_ov002_020c2db8();

    if (mIsInShallowWater != 0)""", """    func_ov002_020c2db8();

    // A missed moving-floor contact must not carry a ground pound
    // through the pile and the terrain underneath it. Only retry inside
    // the solid core, and require a real floor from the collision mesh.
    if (gCurrentSublevel == 6 && mIsAirborne && !mSkipGroundUpdate &&
        mVertSpeed < 0 && IsState(data_ov002_021105a4)) {
        dActor_c *pile = 0;
        while ((pile = dActor_c::FindWithActorID(27, pile)) != 0) {
            const int dx = (mPosX - pile->mPosX) >> 12;
            const int dz = (mPosZ - pile->mPosZ) >> 12;
            const int dy = (mPosY - pile->mPosY) >> 12;
            if (dy >= 188 || dy < -400 || dx*dx + dz*dz > 48*48) continue;
            dBgCh_Gnd probe;
            Vector3 start(mPosX, pile->mPosY + (240<<12), mPosZ);
            probe.SetObjAndPos(start, this);
            if (!probe.DetectClsn() || probe.clsnY < pile->mPosY ||
                probe.clsnY <= mPosY + (8<<12)) continue;
            rg_pile_recovery(mPosX,mPosY,mPosZ,probe.clsnY);
            mPosY = probe.clsnY + (2<<12);
            mVertSpeed = -0x1000;
            break;
        }
    }

    if (mIsInShallowWater != 0)"""),
        ("void daPly_c::func_ov002_020ca940() {",
         'extern "C" int rg_zoom_step(int);\nvoid daPly_c::func_ov002_020ca940() {'),
        ("""    if (*(u16*)(data_0209f49e + (u8)gActivePlayerSlot * 0x18) & 0x8000) {
        old = mUseFarCamera;
        h = gCamera;
        (mUseFarCamera)++;

        if (mUseFarCamera > 2) {
            mUseFarCamera = 0;
        }""", """    u16 *pressed = (u16*)(data_0209f49e + (u8)gActivePlayerSlot * 0x18);
    const bool physicalX = (*pressed & 0x8000) != 0;
    int step = (!physicalX && !mPlayerNo) ? rg_zoom_step(mUseFarCamera) : 0;
    if ((step < 0 && mUseFarCamera == 2) || (step > 0 && mUseFarCamera == 1))
        step = 0;
    if (physicalX || step) {
        old = mUseFarCamera;
        h = gCamera;
        if (step) {
            // Moving away from either extreme must pass through normal.
            mUseFarCamera = old ? 0 : (step < 0 ? 2 : 1);
            if (old == 2) *pressed |= 0x8000; // release St_CameraZoom_Main
        } else {
            mUseFarCamera = old >= 2 ? 0 : old + 1;
        }"""),
        ("""            if (h->func_0200d0ac(mPlayerNo) != 0)
                break;
            mUseFarCamera = 2;""","""            if (h->func_0200d0ac(mPlayerNo) != 0)
                break;
            if (step) { mUseFarCamera = old; break; }
            mUseFarCamera = 2;""")
    ])
    # Widen only render-time tests. BeforeBehavior uses the stock clipper
    # for enemy activation, movement, collision and persistent actor flags.
    patches.setdefault("src/runtime/actor/d_actor.cpp", []).extend([
        ("int dActor_c::BeforeRender()", """extern "C" int rg_clip_aspect(int);
bool rgRenderPlanes(dClipper &copy) {
    const int aspect = rg_clip_aspect(copy.mAspectRatio);
    if (aspect == copy.mAspectRatio || copy.mNearZ <= 0) return false;
    // The side normals depend only on these three projection parameters.
    // Cache them across actors and leave the top/bottom planes bit-exact.
    static int lastAspect, lastNear, lastFov;
    static ClipperPlane left, right;
    if (aspect != lastAspect || copy.mNearZ != lastNear || copy.mFovAngle != lastFov) {
        dClipper next(copy);
        next.mAspectRatio = aspect;
        next.UpdateFrustumPlanes();
        left = next.mPlaneNormals[0];
        right = next.mPlaneNormals[2];
        lastAspect = aspect;
        lastNear = copy.mNearZ;
        lastFov = copy.mFovAngle;
    }
    copy.mPlaneNormals[0] = left;
    copy.mPlaneNormals[2] = right;
    return true;
}

int dActor_c::BeforeRender()"""),
        ("""    if ((flags & 0x20) || ((flags & 8) && (flags & 2)))
        return 0;""", """    // AfterInitResources sets 0x38 and the stock outside-frustum path
    // only ORs in 0x18. Bit 0x20 can therefore survive until the first
    // 4:3 hit even in a visible room. Never reveal a hidden room.
    if (flags & 0x20) {
        if (!(flags & 8) || !(flags & 2) || mCamSpacePosX == 0x7fffffff ||
            (mAreaId >= 0 && !IsAreaShowing(mAreaId))) return 0;
    }
    if ((flags & 8) && (flags & 2)) {
        if (mClipRadius <= 0) return 0;
        dClipper wide(data_0209f43c);
        if (!rgRenderPlanes(wide)) return 0;
        // Behavior sampled the previous view. Reproject with this frame's
        // camera, including after a rapid turn or a vertical pitch change.
        Vector3 world, eye;
        world.x = mPosX >> 3;
        world.y = (mPosY + mClipOffsetY) >> 3;
        world.z = mPosZ >> 3;
        MTX_MultVec43(&world, &data_0209b3ec, &eye);
        u8 plane = mClipResult;
        int distance = wide.ClipSphere(eye, mClipRadius, &plane);
        int limit = data_0209f274 ? mClipDistance << 1 : mClipDistance;
        if (distance == 0x7fffffff || distance > limit) return 0;
    }""")
    ])
    # Overlay 55 owns the mirror fade. Overlay 8 shares the DS address
    # but has unrelated storage here. Fade saturates at 0x1ffff.
    patches.setdefault("src/game/actors/d_a_trs.cpp", []).extend([
        ("extern int data_ov008_02111b6c;", "extern int data_ov055_02111b6c;"),
        ("data_ov008_02111b6c == 0x1f000", "data_ov055_02111b6c >= 0x1f000"),
    ])
    # Behavior skips both coin matrices outside the DS frustum. Refresh
    # only the selected model after render culling, without touching collision,
    # floor probes, shadow submission or the coin's activation timer.
    patches.setdefault("src/game/actors/d_a_coin.cpp", []).append((
        """    if (!(flags & 0x10))
        mCommonModel1.Render(0);
    else
        mCommonModel2.Render(0);""",
        """    dExtCommonModel_c &model = (flags & 0x10) ? mCommonModel2 : mCommonModel1;
    if (flags & 8) {
        Matrix4x3_FromRotationY(&model.mat4x3, mAngleY);
        model.mat4x3.m[9] = mPosX >> 3;
        model.mat4x3.m[10] = mPosY >> 3;
        model.mat4x3.m[11] = mPosZ >> 3;
    }
    model.Render(0);"""))
    # These mechanisms advance their rotation before the off-screen
    # early return. Only rebuild the visual transform for the extra strip.
    for source, actor, update in (
        ("obj_rc_guruguru", "daObjRc_Guruguru_c", "UpdateModelPosAndRotY"),
        ("obj_fl_koma_u", "daObjFl_KomaU_c", "UpdateModelPosAndRotY"),
        ("obj_kurumajiku", "daObjKurumajiku_c", "UpdateModelTransform"),
    ):
        signature = "s32 " + actor + "::Render() {\n"
        patches.setdefault("src/game/actors/d_a_" + source + ".cpp", []).append((
            signature, signature + "    if (mFlags & 8) " + update + "();\n"))
    # Trees have their own per-node render test, independent of BeforeRender.
    patches.setdefault("src/game/actors/d_a_tree.cpp", []).extend([
        ("int daTree_c::Render()\n{", """extern bool rgRenderPlanes(dClipper &);
int daTree_c::Render()
{
    dClipper wide(data_0209f43c);
    rgRenderPlanes(wide);"""),
        ("data_0209f43c.TransformAndClip(", "wide.TransformAndClip("),
    ])
    camera = patches.setdefault("src/engine/view/d_camera.cpp", [])
    camera.extend([
        ("s32 dCamera_c::func_02009e70() {", """extern "C" int rg_camera_step(int level, int kind);
extern "C" int rg_turn_requested();
extern "C" void rg_water_mode(int,int);
extern "C" int rg_camera_yaw(int polar, int previous, int behind, int movement, int close);
extern "C" int rg_camera_pitch(int pitch);
s32 dCamera_c::func_02009e70() {"""),
        ("        fp = mode->flags;\n        r4 = mode->minDist;", """        int orbit = 0;
        int stickPitch = 65536;
        bool turnEnabled = false;
        fp = mode->flags;
        r4 = mode->minDist;"""),
        # Attach to the two paths that set mFlags bit 0x1000 for the touch
        # arrows. Keep fixed, parallel, spiral and scripted paths untouched.
        ("            Mode8DirectionsCamera(view);", """            turnEnabled = true;
            rg_camera_step(gCurrentSublevel, 2);
            Mode8DirectionsCamera(view);"""),
        ("                mFlags |= 0x1000;\n                nearDist = ScaleDistByFov(mode->nearDist);",
         """                mFlags |= 0x1000;
                turnEnabled = true;
                const bool guided = view && view->type == 2;
                orbit = rg_camera_step(gCurrentSublevel, framing || guided ? 3 : 1);
                if (orbit) rg_water_mode(gCurrentSublevel, mode == (CamMode *)&data_02086fcc ? 0 :
                    mode == (CamMode *)&data_02086ff4 ? 1 : 2);
                if (orbit) stickPitch = rg_camera_pitch(mAngleX);
                // Preserve the authored eye/heading when there is no input.
                if (guided && !rg_turn_requested() && stickPitch == 65536) orbit = 0;
                nearDist = ScaleDistByFov(mode->nearDist);"""),
        ("        if (turnInput != 0) {\n            if (sPrevTurnInput == 0)",
         """        if (!turnEnabled) rg_camera_step(gCurrentSublevel, 0);
        if (turnInput != 0) {
            if (sPrevTurnInput == 0)"""),
        ("                        if (turnInput != 0) {\n                            if (turnInput & 0x4000)",
         """                        if (orbit && rg_turn_requested()) {
                            mTurningToTarget = 0;
                            mRecentering = 0;
                        }
                        if (turnInput != 0) {
                            if (turnInput & 0x4000)"""),
        ("void dCamera_c::Mode8DirectionsCamera(CamViewObj *view) {",
         """extern "C" int rg_eight_buttons();
extern "C" int rg_eight_delta();
extern "C" int rg_camera_pitch(int);
void dCamera_c::Mode8DirectionsCamera(CamViewObj *view) {"""),
        ("    flag4000 = data_0209f498[gActivePlayerSlot].held & 0x4000;",
         """    const int extra = rg_eight_buttons();
    flag4000 = (data_0209f498[gActivePlayerSlot].held | extra) & 0x4000;"""),
        ("    if (flag4000 != 0 || mRecentering != 0) {",
         """    const int delta = rg_eight_delta();
    const bool analog = delta != 65536 && !flag4000 &&
        !(data_0209f498[gActivePlayerSlot].held & 0x300) &&
        (delta || (!mRecentering && !(mFlags & 0x60)));
    const int pitch = analog ? rg_camera_pitch(mAngleX) : 65536;
    if (analog) {
        mRecentering = 0;
        mFlags &= ~0x60;
        mViewObj = view;
        mEasedAngleY += delta;
        mBaseAngleOffset = mEasedAngleY - mBaseAngleY;
    } else if (flag4000 != 0 || mRecentering != 0) {"""),
        ("    Vec3_RotateYAndTranslate(&vout.x, &vin.x, mEasedAngleY, &vsrc.x);",
         """    if (pitch != 65536) {
        const int idx = (u16)pitch >> 4;
        vsrc.y = -FX_MUL(tbl[0], FX_SinIdx(idx));
        vsrc.z = FX_MUL(tbl[0], FX_CosIdx(idx));
    }
    // The eight-way focus can lead the player by several hundred units.
    // Orbit the player's XZ, retaining the stage's vertical tracking.
    if (analog) {
        lookAt.x = vin.x;
        lookAt.z = vin.z;
        Vec3_RotateYAndTranslate(&pos.x, &vin.x, mEasedAngleY, &vsrc.x);
        mAngleY = mEasedAngleY;
        mInputYawLag = 0;
        return;
    }
    Vec3_RotateYAndTranslate(&vout.x, &vin.x, mEasedAngleY, &vsrc.x);"""),
        ("s32 f2 = data_0209f498[gActivePlayerSlot].pressed & 0x300;",
         "s32 f2 = (data_0209f498[gActivePlayerSlot].pressed | (extra >> 16)) & 0x300;"),
        ("f1 = data_0209f498[gActivePlayerSlot].held & 0x300;",
         "f1 = (data_0209f498[gActivePlayerSlot].held | extra) & 0x300;"),
        ("if (turnInput != 0 || mRecentering != 0 || mTurningToTarget != 0 ||",
         "if (orbit || turnInput != 0 || mRecentering != 0 || mTurningToTarget != 0 ||"),
        ("                                m = mode;\n                                if (m == (CamMode *)&data_020871ac ||",
         """                                m = mode;
                                if (orbit) {
                                    mAngleY = rg_camera_yaw(mAngleY, sb, (s16)(mTargetPlayer->mAngleY + 0x8000),
                                                            r7, dist < fp);
                                    mInputYawLag = 0;
                                } else if (m == (CamMode *)&data_020871ac ||"""),
        ("                            prevDist = dist;", """                            // Restore the orbit range gradually on unobstructed terrain.
                            // A nearby wall must be able to shorten the camera immediately.
                            if (orbit && !mTurningToTarget && dist >= fp && dist <= r4 &&
                                !(mFlags & 0x80200) && !turnInput) {
                                int desired = r4 - r4/8;
                                if (desired < fp) desired = fp;
                                int next = dist + (desired - dist)/20;
                                if (dist > 0x1000 && next != dist) {
                                    Vec3_MulScalarInPlace(&offset, FX_Div(next, dist));
                                    dist = next;
                                }
                            }
                            prevDist = dist;"""),
        ("                                mInputYawLag -= mAngleY - sb;",
         "                                if (!orbit) mInputYawLag -= mAngleY - sb;"),
        ("                            offset.z = t0;\n                            offset.x = 0;",
         """                            // Pivot at the focus while keeping the zoom radius.
                            if (stickPitch != 65536)
                                t0 = FX_MUL(dist, FX_CosIdx((u16)stickPitch >> 4));
                            offset.z = t0;
                            offset.x = 0;"""),
        ("                        if (mode != (CamMode *)&data_02087094 &&",
         """                        if (stickPitch != 65536) {
                            // Recompute eye height after wall correction. Apply the
                            // original ground and ceiling tests below as usual.
                            Vec3_Sub(&offset, &pos, &lookAt);
                            const int i = (u16)stickPitch >> 4;
                            const int slope = FX_Div(FX_SinIdx(i), FX_CosIdx(i));
                            goalY = lookAt.y - FX_MUL(Vec3_HorzLen(&offset), slope);
                        }
                        if (mode != (CamMode *)&data_02087094 &&"""),
        ("                        Math_Function_0203b14c(&pos.y, goalY, 0x300, 0x14000, 0x100);",
         """                        if (stickPitch != 65536)
                            pos.y = goalY;
                        else
                            Math_Function_0203b14c(&pos.y, goalY, 0x300, 0x14000, 0x100);"""),
    ])
