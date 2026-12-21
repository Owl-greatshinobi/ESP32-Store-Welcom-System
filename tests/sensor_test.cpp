// run_sensor.py injects unmodified sections of firmware/a1.txt at the two markers.
#include <cassert>
#include <initializer_list>
#include <cstdint>
#include <cstdio>
#include <cstring>
// INSERT_TYPES
constexpr int LOW=0, HIGH=1, settingsQ=1, latest=2;
struct End {};
Settings cfg;
Reading state;
uint32_t tick, offset;
int shots;
bool motion, request;
unsigned long echo;
uint32_t millis(){return tick+offset;}
int digitalRead(int pin){assert(pin==PIR_IN);return motion;}
void digitalWrite(int pin,int){assert(pin==TRIG_OUT);}
void delayMicroseconds(unsigned){}
unsigned long pulseIn(int pin,int level,unsigned long timeout){
    assert(pin==ECHO_IN && level==HIGH && timeout==30000);
    ++shots;
    return echo;
}
void xQueuePeek(int q,Settings *out,int){assert(q==settingsQ);*out=cfg;}
void xQueueOverwrite(int q,Reading *in){assert(q==latest);state=*in;}
struct SerialMock {
    bool available(){return request;}
    char read(){request=false;return 'm';}
    void println(const char*){}
    void printf(const char*, ...){}
} Serial;

// One virtual millisecond per loop. No physical pulse duration or scheduler jitter.
void vTaskDelay(int){
    switch(tick){
    case 500: motion=true; break;
    case 29999: assert(shots==0);break;
    case 30100: assert(shots==0); motion=false; break;
    case 30200: motion=true; break;   // observed at 30201
    case 30300: assert(shots==0);break;
    case 30301: assert(shots==1 && state.hits==1 && state.welcome &&
                       state.locked && !state.hitManual && state.hitDistanceMm==858);
                break;
    case 42300: assert(state.welcome);break;
    case 42301: assert(!state.welcome && state.locked); request=true;break;
    case 46300: assert(state.locked && shots==1);break;
    case 46301: assert(!state.locked && !state.welcome);break;
    case 47500: assert(shots==1);motion=false;break;
    case 47510: motion=true;echo=10000;break; // 171.5 cm, out of range
    case 47611: assert(shots==2 && state.count==2 && state.hits==1 &&
                       !state.locked && !std::strcmp(state.result,"OUTSIDE"));
                motion=false; echo=0;break;
    case 47620: motion=true;break;
    case 47721: assert(shots==3 && state.errors==1 && state.count==2 &&
                       state.hits==1 && !std::strcmp(state.result,"NO ECHO"));
                request=true;echo=5000;break;
    case 47822: assert(shots==4 && state.hits==2 && state.hitManual);throw End{};
    }
    ++tick;
    assert(tick<48000);
}
// INSERT_TASK
int main(){
    for(uint32_t base: {uint32_t(0),uint32_t(UINT32_MAX-35000u)}){
        offset=base;tick=shots=0;motion=request=false;echo=5000;
        try{sensors(nullptr);}catch(End&){}
        assert(tick==47822);
        std::puts(base ? "PASS: clock wrap during hold" : "PASS: normal clock");
    }
}
