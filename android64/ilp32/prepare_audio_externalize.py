"""Record exact source boundaries replaced by the native silent audio device.

The compatibility overlay checks every complete old body before removing it.
Replacing source definitions with declarations avoids frontend inlining and
inferred attributes from code that the native device does not execute.
"""
import json
import re
from compile import ROOT

SIGNATURES = {
    "src/engine/sound/Sound.cpp": [
        "void func_020133bc(void)",
        "void LoadGroupAndSetBank(int a, int b)",
        "int Player_PlaySoundEffect(NNSSndHandle *handle, int arg1, int arg2)",
        "void Play(unsigned int j1, unsigned int j2, const Vector3 &v)",
        "int PlayLong(u32 handle, u32 a, u32 b, const Vector3 &pos, s16 e)",
        "unsigned int PlayCharVoice(unsigned int a, unsigned int b, const Vector3 &v)",
        "int Sound_PlayIfNotActive(int a, int b, int c, short d)",
        'extern "C" void func_020132d8(void)',
    ],
    "src/engine/sound/SoundEngine.cpp": [
        'extern "C" int func_02051f1c(void *handle, u32 seqArcNo, int index)',
        'extern "C" int func_02051e60(NNSSndHandle *handle, int playerNo, int bankNo, int playerPrio,\n                             unsigned int seqArcNo, int index)',
        'extern "C" int func_02051fb4(void *handle, unsigned int seqNo)',
        'extern "C" int func_0204fa2c(NNSSndHandle *handle, int fade)',
    ],
}


def main():
    replacements = {}
    for relative, signatures in SIGNATURES.items():
        text = (ROOT / "decomp" / relative).read_text(encoding="utf-8")
        rows = []
        for signature in signatures:
            pattern = re.escape(signature) + r"\s*\{"
            matches = list(re.finditer(pattern, text))
            if len(matches) != 1:
                raise ValueError(f"Review source boundary: {relative}: {signature}")
            match = matches[0]
            cursor, depth = match.end(), 1
            # None of the reviewed bodies contains braces in strings/comments.
            # Keeping the full source text in JSON is the reviewable safeguard.
            while depth:
                depth += (text[cursor] == "{") - (text[cursor] == "}")
                cursor += 1
            rows.append({"before": text[match.start():cursor], "after": signature + ";"})
        replacements[relative] = rows
    target = ROOT / "android64/ilp32/audio_externalize.json"
    target.write_text(json.dumps(replacements, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Recorded {sum(map(len, replacements.values()))} exact audio source boundaries")


if __name__ == "__main__":
    main()
