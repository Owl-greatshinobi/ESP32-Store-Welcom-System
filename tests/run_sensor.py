"""Build an isolated desktop test from the actual Arduino sensor function."""
from pathlib import Path
import os
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "firmware/a1.txt").read_text(encoding="utf-8")
test = (root / "tests/sensor_test.cpp").read_text(encoding="utf-8")

def fragment(start, end):
    i = source.index(start)
    return source[i:source.index(end, i)]

types = fragment("struct Settings {", "Settings cfg;")
pins = fragment("constexpr int PIR_IN", "Adafruit_ST7789 tft(")
func = fragment("void sensors(void *)", "const uint8_t wirePin")
code = test.replace("// INSERT_TYPES", types + pins).replace("// INSERT_TASK", func)

with tempfile.TemporaryDirectory() as home:
    path = Path(home)
    unit = path / "sensor.cpp"
    exe = path / ("sensor.exe" if os.name == "nt" else "sensor")
    unit.write_text(code, encoding="utf-8")
    subprocess.run([os.getenv("CXX", "g++"), "-std=c++17", "-Wall", "-Wextra",
                    str(unit), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
