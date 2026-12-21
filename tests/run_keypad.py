"""Compile the published keypad scan with a simulated passive 4x4 keypad."""
from pathlib import Path
import os
import subprocess
import tempfile

src = (Path(__file__).resolve().parents[1] / "firmware/a1.txt").read_text(encoding="utf-8")
fragment = src[src.index("const uint8_t wirePin"):src.index("int pageNo=0;")]
harness = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
enum { LOW, HIGH, INPUT, INPUT_PULLUP, OUTPUT_OPEN_DRAIN };
int driven=-1, row=-1, col=-1;
void pinMode(int pin,int mode){
    if (pin==34) assert(mode==INPUT);
    if (mode==OUTPUT_OPEN_DRAIN) {assert(driven==-1); driven=pin;}
    else if (pin==driven) driven=-1;
}
void digitalWrite(int pin,int val){assert(pin==driven && val==LOW);}
int digitalRead(int pin){
    if (driven<0 || row<0) return HIGH;
    return ((driven==row && pin==col)||(driven==col && pin==row)) ? LOW : HIGH;
}
void delayMicroseconds(int){}
// SCAN
int main(){
    const int r[]={17,16,14,13}, c[]={34,4,32,33};
    const char expected[]="123A456B789C*0#D";
    assert(scanWires()==0);
    for(int i=0;i<16;++i){
        row=r[i/4]; col=c[i%4];
        unsigned mask=scanWires();
        assert(mask<=255 && wireCount(mask)==2);
        int idx=keyIndex(mask);
        assert(idx>=0 && idx<16 && symbols[idx]==expected[i]);
        assert(driven==-1);
    }
    // Reproduce the original miswiring, then verify the final order above.
    const char swapped[]="12A345B678C9*0D#";
    for(int i=0;i<16;++i){
        row=r[i/4]; col=c[(i%4)^((i&2)?1:0)];
        int idx=keyIndex(scanWires());
        assert(idx>=0 && idx<16 && symbols[idx]==swapped[i]);
    }
    puts("PASS: all 16 keys, swapped columns and input-only GPIO34");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)
    unit = path / "matrix.cpp"
    exe = path / ("matrix.exe" if os.name=="nt" else "matrix")
    unit.write_text(harness.replace("// SCAN", fragment), encoding="utf-8")
    subprocess.run([os.environ.get("CXX","g++"), "-std=c++17", "-Wall", "-Wextra",
                    str(unit), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
