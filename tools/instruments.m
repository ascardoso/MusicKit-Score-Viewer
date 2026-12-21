/* instruments.m
   Instruments made from a list of blocks, not from code. The file named by INSTRUMENTS holds them
   as JSON, which instruments.py writes. Linked into scoredump with the MusicKit. */
#import <MusicKit/MusicKit.h>
#import <MusicKit/midi_spec.h>
#import <MKUnitGenerators/MKUnitGenerators.h>
#import <objc/runtime.h>
#include <math.h>

static NSMutableDictionary *classes;    /* an instrument's name -> its class */
static NSMutableDictionary *made;       /* a class's name -> {blocks, reference, template, at, wires} */

static void fail(NSString *s) { fprintf(stderr, "instrument: %s\n", [s UTF8String]); exit(3); }

/* A unit generator comes in one version for each choice of memory. These letters choose: its output
   and its inputs in X, its table in Y. */
static NSString *memory(NSString *ug)
{
    static NSDictionary *d;
    if (!d) d = [[NSDictionary alloc] initWithObjectsAndKeys: @"x", @"Asymp", @"xxxy", @"Oscgafi", @"xxxy", @"Oscgaf", @"xy", @"Oscg",
        @"xxx", @"Add2", @"xxx", @"Scl1add2", @"xxx", @"Mul2", @"xxxx", @"Mul1add2", @"xxxx", @"Interp", @"xx", @"Scale", @"xx", @"Onepole", @"xx", @"Onezero",
        @"x", @"Unoise", @"x", @"Constant", @"x", @"Out2sum", nil];
    return [d objectForKey: ug];
}

@interface BlockPatch : MKSynthPatch
{
    NSMutableDictionary *now;           /* the note's settings, and those still in force */
    int volume, waiting;                /* waiting: the volume set before the note began, or 0 */
}
@end

@implementation BlockPatch

#define UG(b) ([b objectForKey: @"ug"])
#define ID(b) ([b objectForKey: @"id"])
#define IS(b, name) ([UG(b) isEqual: name])
#define OSC(b) ([UG(b) hasPrefix: @"Oscgaf"])

+ patchTemplateFor: (MKNote *) note
{
    NSMutableDictionary *me = [made objectForKey: NSStringFromClass(self)];
    NSArray *blocks = [me objectForKey: @"blocks"];
    NSMutableDictionary *at = [NSMutableDictionary dictionary], *wires = [NSMutableDictionary dictionary];
    id t = [me objectForKey: @"template"];
    if (t) return t;
    t = [MKPatchTemplate new];
    for (NSDictionary *b in blocks) {
        NSString *m = memory(UG(b));
        Class c = m ? NSClassFromString([NSString stringWithFormat: @"%@UG%@", UG(b), m]) : Nil;
        if (!c) fail([NSString stringWithFormat: @"there is no unit generator called %@", UG(b)]);
        for (NSString *port in [b objectForKey: @"in"])
            if (![c instancesRespondToSelector: NSSelectorFromString([NSString stringWithFormat: @"set%@:", port])])
                fail([NSString stringWithFormat: @"%@ has no input called %@", UG(b), port]);
        [at setObject: [NSNumber numberWithUnsignedInt: [t addUnitGenerator: c]] forKey: ID(b)];
    }
    for (NSDictionary *b in blocks)
        if (!IS(b, @"Out2sum")) [wires setObject: [NSNumber numberWithUnsignedInt: [t addPatchpoint: MK_xPatch]] forKey: ID(b)];
    for (NSDictionary *b in blocks) {
        unsigned u = [[at objectForKey: ID(b)] unsignedIntValue];
        if (IS(b, @"Out2sum")) continue;        /* connected when a note begins */
        for (NSString *port in [b objectForKey: @"in"]) {
            id from = [[b objectForKey: @"in"] objectForKey: port];
            if ([from length] && ![wires objectForKey: from]) fail([NSString stringWithFormat: @"%@ is connected to %@, which is not there", ID(b), from]);
            if ([from length]) [t to: u sel: NSSelectorFromString([NSString stringWithFormat: @"set%@:", port]) arg: [[wires objectForKey: from] unsignedIntValue]];
        }
        [t to: u sel: @selector(setOutput:) arg: [[wires objectForKey: ID(b)] unsignedIntValue]];
    }
    [me setObject: at forKey: @"at"]; [me setObject: wires forKey: @"wires"]; [me setObject: t forKey: @"template"];
    return t;
}

- (NSDictionary *) me { return [made objectForKey: NSStringFromClass([self class])]; }
- (NSArray *) blocks { return [[self me] objectForKey: @"blocks"]; }
- block: (NSString *) name { return [synthElements objectAtIndex: [[[[self me] objectForKey: @"at"] objectForKey: name] unsignedIntValue]]; }
- wire: (NSString *) name
{
    id w = [[[self me] objectForKey: @"wires"] objectForKey: name];
    return w ? [synthElements objectAtIndex: [w unsignedIntValue]] : [orchestra segmentZero: MK_xPatch];
}

/* A value is a number, or [the note's setting, what to use without it]. */
- (double) value: v
{
    id x;
    if (!v || v == [NSNull null]) return MK_NODVAL;
    if ([v isKindOfClass: [NSNumber class]]) return [v doubleValue];
    x = [now objectForKey: [v objectAtIndex: 0]];
    return [x isKindOfClass: [NSNumber class]] ? [x doubleValue] : [self value: [v objectAtIndex: 1]];
}

/* Whether a block uses one of these settings. */
- (BOOL) block: (NSDictionary *) b uses: (NSSet *) given
{
    for (NSString *k in b) {
        id v = [b objectForKey: k];
        if ([v isKindOfClass: [NSArray class]] && [v count]) v = [v objectAtIndex: 0];
        if ([v isKindOfClass: [NSString class]] && [given containsObject: v]) return YES;
    }
    return NO;
}

- (void) apply: (MKNote *) note
{
    MKPhraseStatus status = [self phraseStatus];
    BOOL fresh = status == MK_phraseOn || status == MK_phraseOnPreempt, again = status == MK_phraseRearticulate, turned = fresh;
    NSMutableSet *given = [NSMutableSet set];
    NSString *ref = [[self me] objectForKey: @"reference"];
    void *state = note ? MKInitParameterIteration(note) : NULL;
    int par, pass;
    if (fresh || !now) { [now release]; now = [NSMutableDictionary new]; volume = waiting ? waiting - 1 : MIDI_MAXDATA; waiting = 0; }
    while (note && (par = MKNextParameter(note, state)) != MK_noPar) {
        NSString *k = [MKNote parNameForTag: par];
        id v;
        switch ([note parType: par]) {
            case MK_envelope: v = [note parAsEnvelope: par]; break;
            case MK_waveTable: v = [note parAsWaveTable: par]; break;
            case MK_double: case MK_int: v = [NSNumber numberWithDouble: [note parAsDouble: par]]; break;
            default: v = nil;
        }
        if (par == MK_freq || par == MK_keyNum) { k = @"freq"; v = [NSNumber numberWithDouble: [note freq]]; }
        if (par == MK_controlChange && [note parAsInt: par] == MIDI_MAINVOLUME) { volume = [note parAsInt: MK_controlVal]; turned = YES; }
        if (!v || !k) continue;
        [now setObject: v forKey: k]; [given addObject: k];
    }
    /* Tables, then oscillators, then the rest: a ratio needs the tables' lengths, and a pitch the oscillators.
       The tables of Oscgafi come first, as in the MusicKit's instruments. */
    for (pass = -1; pass < 3; pass++) for (NSDictionary *b in [self blocks]) {
        id u = [self block: ID(b)];
        BOOL set = fresh || [self block: b uses: given];
        if (OSC(b) != (pass < 2)) continue;
        if (pass < 1) { id w = [now objectForKey: [b objectForKey: @"wave"]]; if (set && IS(b, @"Oscgafi") == (pass < 0)) [u setTable: [w isKindOfClass: [MKWaveTable class]] ? w : nil length: 0 defaultToSineROM: YES]; continue; }
        if (OSC(b)) {
            double scale = [ID(b) isEqual: ref] ? 1.0 : (double) [u tableLength] / [[self block: ref] tableLength];
            if (set) [u setIncRatio: [self value: [b objectForKey: @"ratio"]] * scale];
            if (fresh) [u setPhase: [self value: [b objectForKey: @"phase"]]];
        }
        else if (IS(b, @"Asymp") && (set || again)) {
            double from = [self value: [b objectForKey: @"from"]], to = [self value: [b objectForKey: @"to"]];
            NSArray *times = [b objectForKey: @"times"];
            id env = [now objectForKey: [b objectForKey: @"env"]];
            if ([b objectForKey: @"velocity"]) to *= MKMidiToAmpWithSensitivity([self value: [b objectForKey: @"velocity"]], [self value: [b objectForKey: @"sensitivity"]]);
            if (times) {                        /* a modulation depth, in the oscillators' units of pitch */
                double m = [[self block: ref] incAtFreq: [self value: [times objectAtIndex: 0]] * [self value: [times objectAtIndex: 1]]] * [self value: [times objectAtIndex: 2]];
                if (!ref) m = 0;
                from *= m; to *= m;
            }
            else if ([b objectForKey: @"bend"]) { /* a pitch */
                int bend = MKIsNoDVal([self value: [b objectForKey: @"bend"]]) ? MIDI_ZEROBEND : (int) [self value: [b objectForKey: @"bend"]];
                double most = [self value: [b objectForKey: @"bendMost"]];
                from = ref ? [[self block: ref] incAtFreq: MKAdjustFreqWithPitchBend(from, bend, most)] : 0;
                to = ref ? [[self block: ref] incAtFreq: MKAdjustFreqWithPitchBend(to, bend, most)] : 0;
            }
            MKUpdateAsymp(u, [env isKindOfClass: [MKEnvelope class]] ? env : nil, from, to, [self value: [b objectForKey: @"attack"]],
                          [self value: [b objectForKey: @"release"]], [self value: [NSArray arrayWithObjects: @"portamento", [NSNull null], nil]], status);
        }
        else if ((IS(b, @"Onepole") || IS(b, @"Onezero")) && set) {
            double rate = [orchestra samplingRate], cut = [self value: [b objectForKey: @"cutoff"]], c;
            if ([b objectForKey: @"times"]) cut *= [self value: [b objectForKey: @"times"]];
            c = exp(-2 * M_PI * MIN(MAX(cut, 1), rate * .49) / rate);
            if (IS(b, @"Onezero")) { [u setB0: (1 + c) / 2]; [u setB1: -(1 + c) / 2]; }    /* the first half of a high-pass filter */
            else { [u setB0: [b objectForKey: @"high"] ? 1 : 1 - c]; [u setA1: -c]; }
            if (fresh) [u clear];
        }
        else if (IS(b, @"Oscg") && set) {
            if (fresh) [u setTable: nil length: 0 defaultToSineROM: YES];
            [u setFreq: [self value: [b objectForKey: @"freq"]]]; [u setAmp: [self value: [b objectForKey: @"amp"]]];
            if (fresh) [u setPhase: 0.0];
        }
        else if ((IS(b, @"Scl1add2") || IS(b, @"Scale")) && set) [u setScale: [self value: [b objectForKey: @"scale"]]];
        else if (IS(b, @"Constant") && set) [u setConstant: [self value: [b objectForKey: @"value"]]];
        else if (IS(b, @"Out2sum") && (set || turned)) [u setBearing: [self value: [b objectForKey: @"bearing"]] scale: MKMidiToAmpAttenuation(volume)];
    }
}

/* Sent before the first note of a phrase, with the controllers that its part was sent so far. */
- controllerValues: (id) controllers
{
    id v = [controllers objectForKey: [NSNumber numberWithInt: MIDI_MAINVOLUME]];
    waiting = v ? [v intValue] + 1 : 0;
    return self;
}

- noteOnSelf: (MKNote *) note
{
    [self apply: note];
    for (NSDictionary *b in [self blocks]) for (NSString *port in [b objectForKey: @"in"]) {
        NSString *from = [[b objectForKey: @"in"] objectForKey: port];
        if (IS(b, @"Out2sum") || ![from length])        /* an input that nothing is connected to hears silence */
            [[self block: ID(b)] performSelector: NSSelectorFromString([NSString stringWithFormat: @"set%@:", port]) withObject: [self wire: from]];
    }
    [synthElements makeObjectsPerformSelector: @selector(run)];
    return self;
}

- noteUpdateSelf: (MKNote *) note { [self apply: note]; return self; }

/* The note is over when its loudness envelopes are. */
- (double) noteOffSelf: (MKNote *) note
{
    double longest = 0;
    [self apply: note];
    for (NSDictionary *b in [self blocks]) if (IS(b, @"Asymp")) {
        double t = [[self block: ID(b)] finish];
        if ([b objectForKey: @"ends"]) longest = MAX(longest, t);
    }
    return longest;
}

- noteEndSelf
{
    for (NSDictionary *b in [self blocks]) {
        if (IS(b, @"Out2sum")) [[self block: ID(b)] idle];
        if (IS(b, @"Asymp")) [[self block: ID(b)] abortEnvelope];
    }
    return self;
}

- preemptFor: (MKNote *) note
{
    for (NSDictionary *b in [self blocks]) if ([b objectForKey: @"ends"]) [[self block: ID(b)] preemptEnvelope];
    return self;
}
@end

@implementation MKSynthPatch (Instruments)
+ (Class) own_findPatchClass: (NSString *) name
{
    Class c = [classes objectForKey: name];
    return c ? c : [self own_findPatchClass: name];
}
@end

__attribute__((constructor)) static void makeInstruments(void)
{
    NSAutoreleasePool *pool = [[NSAutoreleasePool alloc] init];
    const char *path = getenv("INSTRUMENTS");
    NSData *d = path ? [NSData dataWithContentsOfFile: [NSString stringWithUTF8String: path]] : nil;
    NSDictionary *all = d ? [NSJSONSerialization JSONObjectWithData: d options: 0 error: NULL] : nil;
    if (path && ![all isKindOfClass: [NSDictionary class]]) fail(@"the list of instruments can't be read");
    if (path) {
        classes = [NSMutableDictionary new]; made = [NSMutableDictionary new];
        for (NSString *name in all) {           /* the class has a longer name, so that it can't clash with another */
            NSString *full = [@"BlockPatch_" stringByAppendingString: name];
            Class c = objc_allocateClassPair([BlockPatch class], [full UTF8String], 0);
            if (!c) fail(@"two instruments have the same name");
            objc_registerClassPair(c);
            [classes setObject: c forKey: name];
            [made setObject: [NSMutableDictionary dictionaryWithDictionary: [all objectForKey: name]] forKey: full];
        }
        method_exchangeImplementations(class_getClassMethod([MKSynthPatch class], @selector(findPatchClass:)),
                                       class_getClassMethod([MKSynthPatch class], @selector(own_findPatchClass:)));
    }
    [pool release];
}
