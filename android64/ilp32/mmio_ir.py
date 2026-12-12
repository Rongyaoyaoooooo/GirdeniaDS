"""Route game register accesses to the native IO/GX backend before codegen.

Volatile RAM accesses retain their width and order through the same fixed-width
bridge. Ordinary RAM operations are untouched. This works for both C and C++
SDK units, including register pointers computed inside a function.
"""
import re


def first_operand(text):
    depth = 0
    for index, char in enumerate(text):
        if char in "([{<": depth += 1
        elif char in ")]}>": depth -= 1
        elif char == "," and depth == 0: return text[:index]
    return text


def instrument(ir):
    lines, count = [], 0
    scalar = r"(i8|i16|i32|i64|ptr)"
    for line in ir.splitlines():
        load = re.match(r"^(\s*)(%[-\w.$]+) = load (volatile )?" + scalar + r", ptr (.+)$", line)
        store = re.match(r"^(\s*)store (volatile )?" + scalar + r" (.+)$", line)
        pointer = value = kind = destination = None
        if load:
            indentation, destination, volatile, kind = load[1], load[2], load[3], load[4]
            pointer = first_operand(load[5])
        elif store:
            indentation, volatile, kind = store[1], store[2], store[3]
            value = first_operand(store[4])
            rest = store[4][len(value):]
            if not rest.startswith(", ptr "):
                raise RuntimeError("Unrecognized scalar store: " + line)
            pointer = first_operand(rest[len(", ptr "):])
        else:
            if re.search(r"\b(?:load|store) volatile\b", line):
                raise RuntimeError("Unsupported volatile IO width: " + line)
            lines.append(line); continue
        immediate = re.search(r"inttoptr \(i(?:32|64) (\d+) to ptr\)", pointer)
        is_register = immediate and (0x04000000 <= int(immediate[1]) < 0x04002000
                                     or int(immediate[1]) == 0x04100000)
        if not volatile and not is_register:
            lines.append(line); continue
        width = 4 if kind == "ptr" else int(kind[1:]) // 8
        prefix = f"%sm64ds_mmio_{count}_"
        count += 1
        lines.append(f"{indentation}{prefix}address = ptrtoint ptr {pointer} to i32")
        if load:
            name = destination if kind == "i64" else prefix + "read"
            lines.append(f"{indentation}{name} = call i64 @sm64ds_mmio_read(i32 {prefix}address, i32 {width}) nounwind")
            if kind == "ptr":
                lines += [f"{indentation}{prefix}bits = trunc i64 {name} to i32",
                          f"{indentation}{destination} = inttoptr i32 {prefix}bits to ptr"]
            elif kind != "i64":
                lines.append(f"{indentation}{destination} = trunc i64 {name} to {kind}")
        else:
            if kind == "ptr":
                lines.append(f"{indentation}{prefix}bits = ptrtoint ptr {value} to i32")
                value, kind = prefix + "bits", "i32"
            if kind != "i64":
                lines.append(f"{indentation}{prefix}write = zext {kind} {value} to i64")
                value = prefix + "write"
            lines.append(f"{indentation}call void @sm64ds_mmio_write(i32 {prefix}address, i64 {value}, i32 {width}) nounwind")
    if count:
        lines += ["declare i64 @sm64ds_mmio_read(i32, i32) nounwind",
                  "declare void @sm64ds_mmio_write(i32, i64, i32) nounwind"]
    return "\n".join(lines) + "\n", count
