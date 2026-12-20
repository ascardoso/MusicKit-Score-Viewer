/* scoredump.m
   Linked into the MusicKit's playscore, this writes what a performance of a score contains:
   its parts, notes, envelopes and wave tables, and how each instrument's unit generators
   are connected. build.py runs it. It writes JSON lines to the file named by SCOREDUMP. */
#import <Foundation/Foundation.h>
#import <MusicKit/MusicKit.h>
#import <objc/runtime.h>

extern id realSetUGAddressArg(MKUnitGenerator *, unsigned, id);
extern id realSetUGAddressArgToInt(MKUnitGenerator *, unsigned, DSPAddress);

static FILE *out;
static NSMutableDictionary *links;      /* "ug/arg" -> {to: pointer} */
static NSMutableSet *seen;
static NSMutableDictionary *objects;    /* envelopes and wave tables, by pointer */

static NSString *ptr(id x) { return [NSString stringWithFormat: @"%p", x]; }
static NSString *key(id ug, unsigned arg) { return [NSString stringWithFormat: @"%p/%u", ug, arg]; }

static void emit(id object)
{
    NSData *d = [NSJSONSerialization dataWithJSONObject: object options: 0 error: NULL];
    fwrite([d bytes], 1, [d length], out);
    fputc('\n', out);
}

/* ---- connections ---- */

id MKSetUGAddressArg(MKUnitGenerator *self, unsigned arg, id memory)
{
    if (memory) [links setObject: memory forKey: key(self, arg)];
    return realSetUGAddressArg(self, arg, memory);
}
id MKSetUGAddressArgToInt(MKUnitGenerator *self, unsigned arg, DSPAddress a)
{
    return realSetUGAddressArgToInt(self, arg, a);
}

@implementation MKUnitGenerator (ScoreDump)
- dump_setAddressArg: (unsigned) arg to: (id) memory { return MKSetUGAddressArg(self, arg, memory); }
- dump_setAddressArgToSink: (unsigned) arg { [links setObject: @"sink" forKey: key(self, arg)]; return [self dump_setAddressArgToSink: arg]; }
- dump_setAddressArgToZero: (unsigned) arg { [links setObject: @"zero" forKey: key(self, arg)]; return [self dump_setAddressArgToZero: arg]; }
@end

@implementation MKSynthPatch (ScoreDump)
- dump_noteOn: (MKNote *) note
{
    id r = [self dump_noteOn: note];
    NSMutableArray *elements = [NSMutableArray array];
    int i, n = [synthElements count];
    for (i = 0; i < n; i++) {
        id e = [synthElements objectAtIndex: i];
        NSMutableDictionary *d = [NSMutableDictionary dictionaryWithObject: NSStringFromClass([e class]) forKey: @"cls"];
        [d setObject: ptr(e) forKey: @"id"];
        if ([e isKindOfClass: [MKUnitGenerator class]]) {
            NSMutableArray *args = [NSMutableArray array];
            unsigned a;
            for (a = 0; a < [e argCount]; a++) {
                id to = [links objectForKey: key(e, a)];
                if ([[e class] argSpace: a] == DSP_MS_N) continue;
                [args addObject: [NSArray arrayWithObjects: [[e class] argName: a],
                    to ? ([to isKindOfClass: [NSString class]] ? to : ptr(to)) : @"", nil]];
            }
            [d setObject: args forKey: @"args"];
            [d setObject: [NSNumber numberWithUnsignedInt: [e relocation]->pLoop] forKey: @"order"];
        }
        else {
            [d setObject: [NSNumber numberWithUnsignedInt: [e length]] forKey: @"len"];
            [d setObject: [NSNumber numberWithInt: [e orchAddrPtr]->memSegment] forKey: @"seg"];
        }
        [elements addObject: d];
    }
    emit([NSDictionary dictionaryWithObjectsAndKeys: @"patch", @"t", NSStringFromClass([self class]), @"cls", elements, @"elements", nil]);
    return r;
}
@end

/* ---- the score ---- */

static id number(double v) { return isfinite(v) && !MKIsNoDVal(v) ? [NSNumber numberWithDouble: v] : (id) [NSNull null]; }

static NSString *tableRef(id x, NSString *kind)
{
    NSString *k = ptr(x);
    if (![objects objectForKey: k]) {
        NSMutableDictionary *d = [NSMutableDictionary dictionaryWithObjectsAndKeys: @"object", @"t", k, @"id", kind, @"kind", nil];
        NSMutableArray *pts = [NSMutableArray array];
        NSString *name = MKGetObjectName(x);
        int i;
        if (name) [d setObject: name forKey: @"name"];
        if ([kind isEqual: @"env"]) {
            int n = [x pointCount];
            double *xs = [x xArray], *ys = [x yArray], *ss = [x smoothingArray];
            for (i = 0; i < n; i++)
                [pts addObject: [NSArray arrayWithObjects: number(xs ? xs[i] : i * [x samplingPeriod]), number(ys[i]),
                                          number(ss ? ss[i] : [x defaultSmoothing]), nil]];
            [d setObject: [NSNumber numberWithInt: [x stickPoint]] forKey: @"stick"];
        }
        else {
            double *w = [x dataDoubleLength: 256 scale: 0.0];
            for (i = 0; w && i < 256; i++) [pts addObject: number(w[i])];
            if ([x isKindOfClass: [MKPartials class]]) {
                NSMutableArray *ps = [NSMutableArray array];
                double *f = [x freqRatios], *a = [x ampRatios];
                for (i = 0; f && a && i < [x partialCount]; i++) [ps addObject: [NSArray arrayWithObjects: number(f[i]), number(a[i]), nil]];
                [d setObject: ps forKey: @"partials"];
            }
        }
        [d setObject: pts forKey: @"pts"];
        [objects setObject: x forKey: k];
        emit(d);
    }
    return k;
}

static NSDictionary *pars(MKNote *note)
{
    NSMutableDictionary *d = [NSMutableDictionary dictionary];
    void *state = MKInitParameterIteration(note);
    int par;
    if (!note) return d;
    while ((par = MKNextParameter(note, state)) != MK_noPar) {
        NSString *name = [MKNote parNameForTag: par];
        id v = nil;
        if (!name || ![name length]) continue;
        switch ([note parType: par]) {
            case MK_double: case MK_int: v = number([note parAsDouble: par]); break;
            case MK_string: v = [note parAsString: par]; break;
            case MK_envelope: v = [@"@" stringByAppendingString: tableRef([note parAsEnvelope: par], @"env")]; break;
            case MK_waveTable: v = [@"@" stringByAppendingString: tableRef([note parAsWaveTable: par], @"wave")]; break;
            default: v = @"(object)";
        }
        if (v) [d setObject: v forKey: name];
    }
    return d;
}

@implementation MKScore (ScoreDump)
- dump_readScorefile: (NSString *) name
{
    id r = [self dump_readScorefile: name];
    int i, j;
    NSArray *parts = [self parts];
    const char *flat = getenv("SCOREFLAT");
    if (!r) return r;
    if (flat) [self writeScorefile: [NSString stringWithUTF8String: flat]];
    emit([NSDictionary dictionaryWithObjectsAndKeys: @"score", @"t", pars([self infoNote]), @"info", nil]);
    for (i = 0; i < [parts count]; i++) {
        MKPart *part = [parts objectAtIndex: i];
        NSArray *notes = [part notes];
        NSString *partName = MKGetObjectName(part);
        emit([NSDictionary dictionaryWithObjectsAndKeys: @"part", @"t", partName ? partName : @"", @"name", pars([part infoNote]), @"info", nil]);
        for (j = 0; j < [notes count]; j++) {
            MKNote *n = [notes objectAtIndex: j];
            int type = [n noteType];
            emit([NSDictionary dictionaryWithObjectsAndKeys: @"note", @"t", [NSNumber numberWithInt: type - MK_noteDur], @"type",
                number([n timeTag]), @"time", type == MK_noteDur ? number([n dur]) : [NSNull null], @"dur",
                [NSNumber numberWithInt: [n noteTag]], @"tag", number([n freq]), @"freq", pars(n), @"pars", nil]);
        }
    }
    if (getenv("SCOREONLY")) { fclose(out); exit(0); }
    return r;
}
@end

static void swap(Class c, SEL a, SEL b)
{
    method_exchangeImplementations(class_getInstanceMethod(c, a), class_getInstanceMethod(c, b));
}

__attribute__((constructor)) static void setUp(void)
{
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    const char *path = getenv("SCOREDUMP");
    if (!path || !(out = fopen(path, "w"))) { fprintf(stderr, "scoredump: set SCOREDUMP to the output file\n"); exit(1); }
    links = [[NSMutableDictionary alloc] init];
    objects = [[NSMutableDictionary alloc] init];
    swap([MKUnitGenerator class], @selector(setAddressArg:to:), @selector(dump_setAddressArg:to:));
    swap([MKUnitGenerator class], @selector(setAddressArgToSink:), @selector(dump_setAddressArgToSink:));
    swap([MKUnitGenerator class], @selector(setAddressArgToZero:), @selector(dump_setAddressArgToZero:));
    swap([MKSynthPatch class], @selector(noteOn:), @selector(dump_noteOn:));
    swap([MKScore class], @selector(readScorefile:), @selector(dump_readScorefile:));
    [pool release];
}
