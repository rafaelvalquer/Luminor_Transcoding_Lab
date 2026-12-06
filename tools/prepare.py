"""Fetch pinned upstream, preserve baseline, generate experimental source tree."""
import pathlib, urllib.request, zipfile, shutil, hashlib, re, sys, os
ROOT=pathlib.Path(__file__).resolve().parents[1]; V=ROOT/'vendor'; SHA='faaa895862165acde6df8add722ba4f85a25007d'; URL=f'https://codeload.github.com/BelledonneCommunications/bcg729/zip/{SHA}'
def replace(s,a,b,count=1):
    if s.count(a)!=count: raise RuntimeError('Unexpected upstream pattern: '+a[:90])
    return s.replace(a,b,count)

SEARCH_DISPATCH = '''#include "luminor_runtime.h"
#ifdef LUM_STATIC_FLAGS
#define LUM_SEARCH_ENABLED(feature) ((LUM_STATIC_FLAGS) & (feature))
#else
#define LUM_SEARCH_ENABLED(feature) (luminor_get_flags() & (feature))
#endif
'''

def hoist_fixed_track_energy(source, row_access=False):
    m0_loop = '\t\t\tfor (i=mSwitch[mIndex][2]; i<L_SUBFRAME; i+=5) {'
    source = replace(source, m0_loop, '''#ifdef LUM_PHI_HOIST
\t\t\t/* m1 contributions from m2 and m3 stay fixed throughout the m0 search. */
\t\t\tword32_t energyM1Base[L_SUBFRAME/5];
\t\t\tint m1EnergyIndex = 0;
\t\t\tfor (j=mSwitch[mIndex][3]; j<L_SUBFRAME; j+=5) {
\t\t\t\tenergyM1Base[m1EnergyIndex++] = ADD32(Phi[j][j], ADD32(Phi[j][m2], Phi[j][m3]));
\t\t\t}
#endif
''' + m0_loop)
    m1_loop = '\t\t\t\tfor (j=mSwitch[mIndex][3]; j<L_SUBFRAME; j+=5) {'
    source = replace(source, m1_loop, '''#ifdef LUM_PHI_HOIST
\t\t\t\tconst word32_t *m1Energy = energyM1Base;
#endif
''' + m1_loop)
    energy = '\t\t\t\t\tword32_t energyM2M3M0M1 = ADD32(energyM2M3M0, ADD32(Phi[j][i], ADD32(Phi[j][j], ADD32(Phi[j][m2], Phi[j][m3]))));'
    source_line = next(line for line in source.splitlines() if line.startswith(energy))
    result = replace(source, source_line, '''#ifdef LUM_PHI_HOIST
\t\t\t\t\tword32_t energyM2M3M0M1 = ADD32(energyM2M3M0, ADD32(Phi[j][i], *m1Energy++));
#else
''' + source_line.rstrip() + '\n#endif')
    if row_access:
        result = replace(result, 'energyM1Base[m1EnergyIndex++] = ADD32(Phi[j][j], ADD32(Phi[j][m2], Phi[j][m3]));',
                         'energyM1Base[m1EnergyIndex++] = ADD32(Phi[j][j], ADD32(Phi[m2][j], Phi[m3][j]));')
        result = replace(result, 'ADD32(Phi[j][i], *m1Energy++)', 'ADD32(Phi[i][j], *m1Energy++)')
    return result

def patch(base,candidate):
    if candidate.exists(): shutil.rmtree(candidate)
    shutil.copytree(base,candidate)
    p=candidate/'src/computeLP.c'; s=p.read_text(encoding='utf-8'); sig='void computeLP(word16_t signal[], word16_t LPCoefficientsQ12[], word32_t reflectionCoefficients[], word32_t autoCorrelationCoefficients[], word32_t noLagAutocorrelationCoefficients[], int8_t *autoCorrelationCoefficientsScale, uint8_t autoCorrelationCoefficientsNumber)'
    s=replace(s,sig,sig.replace('void computeLP','void luminorComputeLP').replace('Number)','Number, const int64_t *raw)'))
    s=replace(s,'for (i=0; i<L_LP_ANALYSIS_WINDOW; i++) {\n\t\twindowedSignal[i]', 'if (!raw) for (i=0; i<L_LP_ANALYSIS_WINDOW; i++) {\n\t\twindowedSignal[i]')
    s=replace(s,'for (i=0; i<L_LP_ANALYSIS_WINDOW; i++) {\n\t\tacc64 = MAC64(acc64, windowedSignal[i], windowedSignal[i]);\n\t}', 'if (raw) acc64 = raw[0];\n\telse for (i=0; i<L_LP_ANALYSIS_WINDOW; i++) {\n\t\tacc64 = MAC64(acc64, windowedSignal[i], windowedSignal[i]);\n\t}')
    s=replace(s,'acc64=0;\n\t\t\tfor (j=i; j<L_LP_ANALYSIS_WINDOW; j++) {','acc64=0;\n\t\t\tif (raw) acc64 = raw[i];\n\t\t\telse for (j=i; j<L_LP_ANALYSIS_WINDOW; j++) {')
    s=replace(s,'word32_t acc32=0;\n\t\t\tfor (j=i; j<L_LP_ANALYSIS_WINDOW; j++) {','word32_t acc32=0;\n\t\t\tif (raw) acc32 = (word32_t)raw[i];\n\t\t\telse for (j=i; j<L_LP_ANALYSIS_WINDOW; j++) {')
    s+='\n'+sig+' {\n luminorComputeLP(signal,LPCoefficientsQ12,reflectionCoefficients,autoCorrelationCoefficients,noLagAutocorrelationCoefficients,autoCorrelationCoefficientsScale,autoCorrelationCoefficientsNumber,0);\n}\n'; p.write_text(s,encoding='utf-8')
    p=candidate/'src/encoder.c'; s=p.read_text(encoding='utf-8'); sig='void bcg729Encoder(bcg729EncoderChannelContextStruct *encoderChannelContext, const int16_t inputFrame[], uint8_t bitStream[], uint8_t *bitStreamLength)'
    decl='''\n#include "luminor_simd.h"
#include "luminor_runtime.h"
#include "luminor_soa.h"
#include "codebooks.h"
void luminorComputeLP(word16_t[], word16_t[], word32_t[], word32_t[], word32_t[], int8_t*, uint8_t, const int64_t*);
'''
    s=replace(s,sig,decl+'\n'+sig.replace('void bcg729Encoder','static void luminorEncodePrepared').replace('*bitStreamLength)','*bitStreamLength, const int64_t *raw)'))
    s=replace(s,'preProcessing(encoderChannelContext, inputFrame, encoderChannelContext->signalLastInputFrame);','if (!raw) preProcessing(encoderChannelContext, inputFrame, encoderChannelContext->signalLastInputFrame);')
    call='computeLP(encoderChannelContext->signalBuffer, LPCoefficients, reflectionCoefficients, autoCorrelationCoefficients, noLagAutoCorrelationCoefficients, &autoCorrelationCoefficientsScale, (encoderChannelContext->VADChannelContext != NULL)?(NB_LSP_COEFF+3):(NB_LSP_COEFF+1));'
    s=replace(s,call,call.replace('computeLP(', 'luminorComputeLP(').replace('));', '), raw);'))
    s+='\n'+sig+''' {
 luminorEncodePrepared(encoderChannelContext,inputFrame,bitStream,bitStreamLength,0);
}
/* Experimental: only LPC autocorrelation is vectorized across independent channels. */
void luminorBatchEncode(bcg729EncoderChannelContextStruct **ctx, const int16_t **pcm, uint8_t **out, uint8_t *lengths, int count, int mode) {
 int16_t windows[16][240];
 int64_t raw[16][13];
 int c,i;
 if (count<1 || count>16) return;
 { LUM_SCOPE(P_WINDOW);
 for(c=0;c<count;c++) {
   preProcessing(ctx[c], pcm[c], ctx[c]->signalLastInputFrame);
   for(i=0;i<240;i++) windows[c][i] = MULT16_16_P15(ctx[c]->signalBuffer[i],wlp[i]);
 }
 }
 { LUM_SCOPE(P_LPC_SIMD);
 if(mode==1) for(c=0;c<count;c++) luminor_corr_single(windows[c],raw[c]);
 else if(mode==2) for(c=0;c<count;c++) luminor_corr_single_fast(windows[c],raw[c],ctx[c]->VADChannelContext?13:11);
 else if(mode==3) { int lags=11; for(c=0;c<count;c++) if(ctx[c]->VADChannelContext) lags=13; luminor_corr_multi_fast(windows,count,raw,lags); }
 else if(mode==4 && count<8) for(c=0;c<count;c++) luminor_corr_single_fast(windows[c],raw[c],ctx[c]->VADChannelContext?13:11);
 else luminor_corr_multi(windows,count,raw);
 }
 for(c=0;c<count;c++) luminorEncodePrepared(ctx[c],pcm[c],out[c],&lengths[c],raw[c]);
}

void luminor_soa_init(LuminorSoaBatch *batch) {
 batch->slot=2;
 batch->lags=11;
 memset(batch->history,0,sizeof(batch->history));
 for(int c=0;c<batch->count;c++) {
   const bcg729EncoderChannelContextStruct *ctx=batch->encoder[c];
   if(ctx->VADChannelContext) batch->lags=13;
   for(int i=0;i<160;i++) batch->history[i/80][i%80][c]=ctx->signalBuffer[i];
 }
}

void luminor_soa_encode(LuminorSoaBatch *batch, uint8_t lengths[16]) {
 int64_t raw[16][13];
 {
   LUM_SCOPE(P_SOA_STATE);
   for(int c=0;c<batch->count;c++) {
     bcg729EncoderChannelContextStruct *ctx=batch->encoder[c];
     preProcessing(ctx,batch->input[c],ctx->signalLastInputFrame);
     for(int i=0;i<80;i++) batch->history[batch->slot][i][c]=ctx->signalLastInputFrame[i];
   }
 }
 luminor_corr_soa(batch->history,batch->slot,batch->count,wlp,raw,batch->lags);
 {
   LUM_SCOPE(P_SOA_STATE);
   batch->slot=(batch->slot+1)%3;
 }
 for(int c=0;c<batch->count;c++) {
   luminorEncodePrepared(batch->encoder[c],batch->input[c],batch->output[c],&lengths[c],raw[c]);
 }
}
'''; p.write_text(s,encoding='utf-8')
    # AVX2 experiments change only independent dot products. Preserve search order, ties,
    # fixed-point arithmetic and the scalar paths. Reject unexpected upstream revisions.
    p=candidate/'src/findOpenLoopPitchDelay.c'; s=p.read_text(encoding='utf-8')
    s=SEARCH_DISPATCH+s
    s=replace(s,'for (i=0; i<L_FRAME; i+=2,j+=2) {', 'if (LUM_SEARCH_ENABLED(LUM_PITCH)) return luminor_pitch_dot(inputSignal, inputSignal-index);\n\tfor (i=0; i<L_FRAME; i+=2,j+=2) {')
    p.write_text(s,encoding='utf-8')
    p=candidate/'src/fixedCodebookSearch.c'; s=p.read_text(encoding='utf-8')
    s=SEARCH_DISPATCH+s
    s=replace(s,'correlationSignal32[n] = 0;\n\t\tfor (i=n; i<L_SUBFRAME; i++) {','correlationSignal32[n] = 0;\n\t\tif (LUM_SEARCH_ENABLED(LUM_FIXED)) correlationSignal32[n] = luminor_dot32(fixedCodebookTargetSignal+n, impulseResponse, L_SUBFRAME-n);\n\t\telse for (i=n; i<L_SUBFRAME; i++) {')
    s=hoist_fixed_track_energy(s)
    p.write_text(s,encoding='utf-8')
    p=candidate/'src/adaptativeCodebookSearch.c'; s=p.read_text(encoding='utf-8')
    s=SEARCH_DISPATCH+s
    s=replace(s,'for (j=0; j<L_SUBFRAME; j++) {\n\t\t\tcorrelation = MAC16_32_Q12(correlation, excitationVector[j-i], backwardFilteredTargetSignal[j]);','if (LUM_SEARCH_ENABLED(LUM_ADAPTIVE)) correlation = luminor_q12_dot(excitationVector-i, backwardFilteredTargetSignal, L_SUBFRAME);\n\t\telse for (j=0; j<L_SUBFRAME; j++) {\n\t\t\tcorrelation = MAC16_32_Q12(correlation, excitationVector[j-i], backwardFilteredTargetSignal[j]);')
    p.write_text(s,encoding='utf-8')
    instrument(candidate,True)

# Only compiled in dedicated profile binaries. Normal benchmarks have no timers in codec.
PROFILE_FUNCTIONS={
 'computeLP.c': [('computeLP','P_LPC'),('autoCorrelation2LP','P_LEVINSON')],
 'LP2LSPConversion.c':[('LP2LSPConversion','P_LSP_CONV')],
 'LSPQuantization.c':[('LSPQuantization','P_LSP_QUANT')],
 'computeWeightedSpeech.c':[('computeWeightedSpeech','P_WEIGHTED')],
 'findOpenLoopPitchDelay.c':[('findOpenLoopPitchDelay','P_PITCH'),('getCorrelation','P_PITCH_CORR')],
 'adaptativeCodebookSearch.c':[('adaptativeCodebookSearch','P_ADAPTIVE')],
 'computeAdaptativeCodebookGain.c':[('computeAdaptativeCodebookGain','P_GAIN_ADAPT')],
 'fixedCodebookSearch.c':[('fixedCodebookSearch','P_FIXED'),('computeImpulseResponseCorrelationMatrix','P_PHI'),('computePhiDiagonal','P_PHI_DIAGONAL')],
 'gainQuantization.c':[('gainQuantization','P_GAIN_QUANT')],
 'LPSynthesisFilter.c':[('LPSynthesisFilter','P_SYNTH')],
 'preProcessing.c':[('preProcessing','P_PREPROCESS')],
 'postFilter.c':[('postFilter','P_POSTFILTER')],
 'postProcessing.c':[('postProcessing','P_POSTPROCESS')],
 'utils.c':[('synthesisFilter','P_SYNTH'),('correlateVectors','P_CORRELATE')],
}
def instrument(tree,candidate=False):
    for filename, functions in PROFILE_FUNCTIONS.items():
        p=tree/'src'/filename; s=p.read_text(encoding='utf-8')
        if '#include "luminor_runtime.h"' not in s:s='#include "luminor_runtime.h"\n'+s
        for name,phase in functions:
            if candidate and name=='computeLP':name='luminorComputeLP'
            pattern=r'(?m)^[^\n;{}/*]*\b'+re.escape(name)+r'\s*\([^;{}]*?\)\s*\{'
            s,n=re.subn(pattern,lambda m:m.group(0)+'\n LUM_SCOPE('+phase+');',s)
            if n!=1:raise RuntimeError(f'Profiler: unexpected definition {filename}:{name}, matches={n}')
        p.write_text(s,encoding='utf-8')

def add_fused_phi(source):
    source = replace(source, '#include "basicOperationsMacros.h"', '''#include "basicOperationsMacros.h"
#ifdef LUM_PHI_FUSED
#include "fused_phi.h"
_Static_assert(L_SUBFRAME == LUM_PHI_SIZE, "Phi size must match the codec subframe");
#endif
#ifdef LUM_PHI_COMPACT
#define LUM_PHI_MATRIX LumCompactPhi *Phi
#define LUM_PHI_DIAGONAL(i) Phi->diagonal[(i)]
#ifdef LUM_PHI_INDEXED
#define LUM_PHI_VALUE(row, column) lum_compact_phi_read_indexed(&Phi, (row), (column))
#else
#define LUM_PHI_VALUE(row, column) lum_compact_phi_read(&Phi, (row), (column))
#endif
#else
#define LUM_PHI_MATRIX word32_t Phi[L_SUBFRAME][L_SUBFRAME]
#define LUM_PHI_DIAGONAL(i) Phi[(i)][(i)]
#define LUM_PHI_VALUE(row, column) Phi[(row)][(column)]
#endif
#ifdef LUM_PULSE_PAIRS_DIRECT
#define LUM_PHI_BLOCK_PARAMETER , word32_t (*track_blocks)[8][8]
#else
#define LUM_PHI_BLOCK_PARAMETER
#endif
#ifdef LUM_PULSE_GRAM_POSITIVE
#define LUM_PHI_GRAM_PARAMETER , int *positive_energies
#define LUM_PHI_GRAM_ARGUMENT , &positive_energies
#else
#define LUM_PHI_GRAM_PARAMETER
#define LUM_PHI_GRAM_ARGUMENT
#endif''')
    signature = 'void computeImpulseResponseCorrelationMatrix(word16_t impulseResponse[], word16_t correlationSignal[], int correlationSignalSign[], word32_t Phi[L_SUBFRAME][L_SUBFRAME])'
    source = replace(source, signature, signature.replace('word32_t Phi[L_SUBFRAME][L_SUBFRAME]',
                                                          'LUM_PHI_MATRIX LUM_PHI_BLOCK_PARAMETER LUM_PHI_GRAM_PARAMETER'), 2)
    dense = '\tword32_t Phi[L_SUBFRAME][L_SUBFRAME] = {{0}};'
    source = replace(source, dense, '#ifdef LUM_PHI_COMPACT\n\tLumCompactPhi Phi;\n#else\n' + dense + '\n#endif')
    for old, new in (('Phi[iComp][iComp] = SHR', 'LUM_PHI_DIAGONAL(iComp) = SHR'),
                     ('if (Phi[0][0]>0x6666666)', 'if (LUM_PHI_DIAGONAL(0)>0x6666666)'),
                     ('countLeadingZeros((Phi[0][0]<<1)', 'countLeadingZeros((LUM_PHI_DIAGONAL(0)<<1)'),
                     ('Phi[i][i] = SHR(Phi[i][i],PhiScaling)', 'LUM_PHI_DIAGONAL(i) = SHR(LUM_PHI_DIAGONAL(i),PhiScaling)')):
        source = replace(source, old, new)
    for line in ('\tint correlationSignalSignInv[L_SUBFRAME];',
                 '\t\t\tcorrelationSignalSignInv[i] = -1;',
                 '\t\t\tcorrelationSignalSignInv[i] = 1;'):
        source = replace(source, line, '#ifndef LUM_PHI_FUSED\n' + line + '\n#endif')
    diagonal_start = '\t/* Compute all diagonals but the 34, 29, 24, 19, 14, 9 and 4*/'
    normalize_start = '\t/* correlationSignal -> absolute value and get sign (and his inverse in an array) */'
    source = replace(source, diagonal_start, '#ifndef LUM_PHI_FUSED\n' + diagonal_start)
    source = replace(source, normalize_start, '#endif\n' + normalize_start)
    sign_start = '\t/* modify the signs according to eq56 */'
    source = replace(source, sign_start, '''#ifdef LUM_PHI_INDEXED
\tlum_fused_phi_indexed(impulseResponse, correlationSignalSign, PhiScaling, Phi);
#elif defined(LUM_PHI_COMPACT)
\tlum_fused_phi_compact(impulseResponse, correlationSignalSign, PhiScaling, Phi);
#elif defined(LUM_PULSE_PAIRS_DIRECT)
\tlum_fused_phi_with_blocks(impulseResponse, correlationSignalSign, PhiScaling, Phi, track_blocks);
#elif defined(LUM_PHI_SPARSE)
\tlum_fused_phi_sparse(impulseResponse, correlationSignalSign, PhiScaling, Phi);
#elif defined(LUM_PHI_FUSED)
\tlum_fused_phi_diagonals(impulseResponse, correlationSignalSign, PhiScaling, Phi);
#else
''' + sign_start)
    diagonal_comment = '/* compute a diagonal of Phi values:'
    matrix, remainder = source.split(diagonal_comment, 1)
    end = matrix.rindex('\treturn;')
    return matrix[:end] + '#endif\n' + matrix[end:] + diagonal_comment + remainder

def add_pulse_top_two(source):
    source = replace(source, '#include "fixedCodebookSearch.h"', '''#include "fixedCodebookSearch.h"
#ifdef LUM_PULSE_TOP_TWO
#include "pulse_top2.h"
_Static_assert(L_SUBFRAME == LUM_PULSE_TRACKS * LUM_PULSES_PER_TRACK, "Pulse tracks must fit the subframe");
#endif''')
    search_start = '\tfor (m3Base=3; m3Base<5; m3Base++) {'
    source = replace(source, search_start, '''#ifdef LUM_PULSE_TOP_TWO
\tLumPulsePair track_peaks[3];
\tfor (int track=2; track<=4; ++track)
\t\ttrack_peaks[track-2] = lum_pulse_top_two(correlationSignal, track);
#endif
''' + search_start)
    first = next(line for line in source.splitlines() if line.lstrip().startswith('int firstM2 ='))
    source = replace(source, first, '#ifndef LUM_PULSE_TOP_TWO\n' + first + '\n#endif')
    original_start = '\t\t\t\tword16_t correlationM2 = -1;'
    original_end = next(line for line in source.splitlines() if 'firstM2 = currentM2;' in line)
    source = replace(source, original_start, '''#ifdef LUM_PULSE_TOP_TWO
\t\t\t\tconst LumPulse peak = track_peaks[mSwitch[mIndex][0]-2].candidates[i];
\t\t\t\tconst word16_t correlationM2 = peak.correlation;
\t\t\t\tconst int currentM2 = peak.index;
\t\t\t\tword32_t energyM2;
#else
''' + original_start)
    return replace(source, original_end, original_end + '\n#endif')

def add_fixed_g1_rcm(source):
    source = replace(source, '#include "fixedCodebookSearch.h"', '''#include "fixedCodebookSearch.h"
#ifdef LUM_FIXED_G1_RCM
#include "fixed_g1_rcm.h"
#ifndef LUM_FIXED_G1_RCM_KEEP
#define LUM_FIXED_G1_RCM_KEEP LUM_RCM_DEFAULT_KEEP
#endif
_Static_assert(L_SUBFRAME == LUM_RCM_SUBFRAME, "Fixed-G1-RCM size must match the codec subframe");
_Static_assert(LUM_FIXED_G1_RCM_KEEP >= LUM_RCM_MIN_KEEP && LUM_FIXED_G1_RCM_KEEP <= LUM_RCM_MAX_KEEP,
               "Fixed-G1-RCM retains two to five candidates per free track");
#endif''')
    search = '\t/* search for impulses leading to a max in C^2/E : spec 3.8.1 eq53 */'
    source = replace(source, search, '''#ifdef LUM_FIXED_G1_RCM
\tint pulse[LUM_RCM_TRACKS];
\tif (lum_fixed_g1_rcm(correlationSignal, Phi, pulse, LUM_FIXED_G1_RCM_KEEP)) {
\t\ti0 = pulse[0]; i1 = pulse[1]; i2 = pulse[2]; i3 = pulse[3];
\t\tjx = i3 % 5 - 3;
\t} else {
#endif
''' + search)
    vector = '\t/* compute the fixedCodebookVector */'
    return replace(source, vector, '''#ifdef LUM_FIXED_G1_RCM
\t}
#endif
''' + vector)

def add_postfilter_residual(source):
    source = replace(source, '#include "g729FixedPointMath.h"', '''#include "g729FixedPointMath.h"
#ifdef LUM_POSTFILTER_PROFILE
#include "luminor_runtime.h"
#endif
#ifdef LUM_POSTFILTER_RESIDUAL_AVX2
#include "postfilter_residual_avx2.h"
_Static_assert(L_SUBFRAME == 40 && NB_LSP_COEFF == 10, "unexpected residual filter geometry");
#ifdef LUM_VALIDATE_POSTFILTER_RESIDUAL
#include "postfilter_residual_real.h"
#endif
#endif''')
    scope = 'word16_t *postFilteredSignal)\n{\n\tint i,j;'
    source = replace(source, scope, '''word16_t *postFilteredSignal)
{
#ifdef LUM_POSTFILTER_PROFILE
\tLUM_SCOPE(P_POSTFILTER);
#endif
\tint i,j;''')
    anchor = '\tfor (i=0; i<L_SUBFRAME; i++) {\n\t\tword32_t acc = SSHL((word32_t)reconstructedSpeech[i], 12);'
    source = replace(source, anchor, '''#ifdef LUM_POSTFILTER_RESIDUAL_AVX2
\tint use_residual_avx2 = __builtin_cpu_supports("avx2");
#ifdef LUM_VALIDATE_POSTFILTER_RESIDUAL
\tif (lum_force_residual_scalar) use_residual_avx2 = 0;
#endif
\tif (use_residual_avx2) {
\t\tlum_postfilter_residual_avx2(reconstructedSpeech, LPGammaNCoefficients, residualSignal, scaledResidualSignal);
\t} else
#endif
''' + anchor)
    after = '\t/*** Compute the maximum correlation on scaledResidualSignal'
    return replace(source, after, '''#if defined(LUM_POSTFILTER_RESIDUAL_AVX2) && defined(LUM_VALIDATE_POSTFILTER_RESIDUAL)
\tlum_check_postfilter_residual(reconstructedSpeech, LPGammaNCoefficients, residualSignal,
\t\tscaledResidualSignal, subframeIndex, use_residual_avx2);
#endif

''' + after)

def add_postfilter_stage_profile(source):
    stages = (
        ('\t/*** Compute the residual signal as described', 'P_PF_RESIDUAL'),
        ('\t/*** Compute the maximum correlation on scaledResidualSignal', 'P_PF_DELAY_SEARCH'),
        ('\t/*** Compute the signal energy', 'P_PF_ENERGY'),
        ('\t/* eq78:', 'P_PF_LONG_TERM'),
        ('\t/* Tilt Compensation Filter', 'P_PF_TILT'),
        ('\t/* synthesis filter 1/', 'P_PF_SHORT_TERM'),
        ('\t/* Adaptive Gain Control spec A.4.2.4', 'P_PF_GAIN'),
        ('\t/* shift buffers if needed */', 'P_PF_HISTORY'),
    )
    for index, (anchor, phase) in enumerate(stages):
        # Every transition closes the previous nested interval before starting the next.
        action = '\tLumScope stage;' if index == 0 else '\tlum_exit(&stage);'
        source = replace(source, anchor, f'#ifdef LUM_POSTFILTER_STAGES\n{action}\n'
                         f'\tlum_enter(&stage, {phase});\n#endif\n{anchor}')
    return replace(source, '\treturn;\n}', '#ifdef LUM_POSTFILTER_STAGES\n\tlum_exit(&stage);\n#endif\n\treturn;\n}')


def split_postfilter_synthesis(source):
    source = replace(source, '#include "g729FixedPointMath.h"', '''#include "g729FixedPointMath.h"
#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
#include "postfilter_batch.h"
#endif''')
    signature = '''void postFilter(bcg729DecoderChannelContextStruct *decoderChannelContext, word16_t *LPCoefficients, word16_t *reconstructedSpeech, int16_t intPitchDelay, int subframeIndex,
\t\tword16_t *postFilteredSignal)'''
    source = replace(source, signature, '''#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
void lum_prepare_postfilter(bcg729DecoderChannelContextStruct *decoderChannelContext, word16_t *LPCoefficients,
\t\tword16_t *reconstructedSpeech, int16_t intPitchDelay, int subframeIndex, LumPostFilterInput *input)
#else
''' + signature + '\n#endif')
    coefficients = '\tword16_t LPGammaDCoefficients[NB_LSP_COEFF]; /* in Q12 */'
    source = replace(source, coefficients, '''#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
\tword16_t *LPGammaDCoefficients = input->coefficients;
#else
''' + coefficients + '\n#endif')
    tilt_and_gain = '''\tword16_t tiltCompensatedSignal[L_SUBFRAME]; /* in Q0 */
\tword16_t gainScalingFactor; /* in Q12 */
\tuword32_t shortTermFilteredResidualSignalSquareSum = 0;'''
    source = replace(source, tilt_and_gain, '''#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
\tword16_t *tiltCompensatedSignal = input->tilt;
#else
''' + tilt_and_gain + '\n#endif')
    # Close preparation immediately after the long-term memory update.
    boundary = '''\tdecoderChannelContext->longTermFilteredResidualSignal[-1] = decoderChannelContext->longTermFilteredResidualSignal[L_SUBFRAME-1];'''
    source = replace(source, boundary, boundary + '''
#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
}

void lum_finish_postfilter(bcg729DecoderChannelContextStruct *decoderChannelContext, word16_t *reconstructedSpeech,
\t\tint subframeIndex, word16_t *postFilteredSignal)
{
\tint i;
\tword16_t gainScalingFactor; /* in Q12 */
\tuword32_t shortTermFilteredResidualSignalSquareSum = 0;
#else''')
    synthesis = '\tsynthesisFilter(tiltCompensatedSignal, LPGammaDCoefficients, decoderChannelContext->shortTermFilteredResidualSignal);'
    source = replace(source, synthesis, synthesis + '\n#endif')
    return source + '''
#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
''' + signature + '''
{
\tLumPostFilterInput input;
\tlum_prepare_postfilter(decoderChannelContext, LPCoefficients, reconstructedSpeech, intPitchDelay, subframeIndex, &input);
\tsynthesisFilter(input.tilt, input.coefficients, decoderChannelContext->shortTermFilteredResidualSignal);
\tlum_finish_postfilter(decoderChannelContext, reconstructedSpeech, subframeIndex, postFilteredSignal);
}
#endif
'''

def add_postfilter_agc_stages(source):
    # Reuse the pinned scalar setup and history operations, omitting only the
    # scalar recurrence. The original per-channel finish remains the fallback.
    short_history = next(line for line in source.splitlines()
                         if line.startswith('\tmemcpy(decoderChannelContext->shortTermFilteredResidualSignalBuffer,'))
    denominator_start = source.index('\t/*** compute G(gain scaling factor)')
    denominator_end = source.index('\t/* if the sum is null we can\'t compute gain', denominator_start)
    setup_start = source.index('\t\t/* compute ∑s(n)^2 scale', denominator_end)
    setup_end = source.index('\t\t/* Compute the signal according to eq89', setup_start)
    history_start = source.index('\t/* shift buffers if needed */', setup_end)
    history_end = source.index('#ifdef LUM_POSTFILTER_STAGES\n\tlum_exit(&stage);', history_start)
    setup = '\n'.join(line.removeprefix('\t') for line in source[setup_start:setup_end].splitlines())
    return source + '''
#ifdef LUM_POSTFILTER_AGC_SIMD
int lum_prepare_postfilter_agc(bcg729DecoderChannelContextStruct *decoderChannelContext,
\t\tword16_t *reconstructedSpeech, word16_t *scaling)
{
\tint i;
\tword16_t gainScalingFactor;
\tuword32_t shortTermFilteredResidualSignalSquareSum = 0;
''' + short_history + '\n' + source[denominator_start:denominator_end] + '''
\tif (shortTermFilteredResidualSignalSquareSum == 0) {
\t\t*scaling = 0;
\t\treturn 0;
\t}
''' + setup + '''
\t*scaling = gainScalingFactor;
\treturn 1;
}

void lum_finish_postfilter_agc(bcg729DecoderChannelContextStruct *decoderChannelContext,
\t\tint subframeIndex, word16_t gain)
{
\tdecoderChannelContext->previousAdaptativeGain = gain;
''' + source[history_start:history_end] + '''}
#endif
'''


def add_adaptive_interpolation(source, signature):
    source = replace(source, '#include "codebooks.h"', '''#include "codebooks.h"
#ifdef LUM_ADAPTIVE_INTERP_AVX2
#include "adaptive_interp_avx2.h"
_Static_assert(L_SUBFRAME == 40 && L_PAST_EXCITATION == 154, "unexpected adaptive interpolation geometry");
#endif''')
    return replace(source, signature, signature + '''
#ifdef LUM_ADAPTIVE_INTERP_AVX2
\tif (lum_try_adaptive_interp(excitationVector, intPitchDelay, fracPitchDelay, b30)) return;
#endif''')


def make_fixed_wrap(base, tree):
    if tree.exists():
        shutil.rmtree(tree)
    shutil.copytree(base, tree)
    postfilter = tree / 'src' / 'postFilter.c'
    source = add_postfilter_residual(postfilter.read_text(encoding='utf-8'))
    source = split_postfilter_synthesis(add_postfilter_stage_profile(source))
    postfilter.write_text(add_postfilter_agc_stages(source), encoding='utf-8', newline='\n')
    for name, signature in (
        ('adaptativeCodebookSearch.c',
         'void generateAdaptativeCodebookVector(word16_t excitationVector[], int16_t intPitchDelay, int16_t fracPitchDelay)\n{'),
        ('decodeAdaptativeCodeVector.c',
         'void computeAdaptativeCodebookVector(word16_t *excitationVector, int16_t fracPitchDelay, int16_t intPitchDelay) {'),
    ):
        path = tree / 'src' / name
        source = add_adaptive_interpolation(path.read_text(encoding='utf-8'), signature)
        path.write_text(source, encoding='utf-8', newline='\n')
    replacements = {
        'adaptativeCodebookSearch.c': [
            ('MAC16_32_Q12(correlation, excitationVector[j-i], backwardFilteredTargetSignal[j])',
             'lum_wrap_mac_q(correlation, excitationVector[j-i], backwardFilteredTargetSignal[j], 12)'),
        ],
        'LSPQuantization.c': [
            ('MAC16_16(acc, difftargetVectorL1, difftargetVectorL1)',
             'lum_wrap_mac32(acc, difftargetVectorL1, difftargetVectorL1)'),
            *[(f'MAC16_16(acc, difftargetVectorL1L{band}, MULT16_16_Q11(difftargetVectorL1L{band}, weights[j]))',
               f'lum_wrap_mac32(acc, difftargetVectorL1L{band}, MULT16_16_Q11(difftargetVectorL1L{band}, weights[j]))')
              for band in (2, 3)],
        ],
        'gainQuantization.c': [
            ('SHL32(gc, 14)', 'lum_wrap_shift32(gc, 14)'),
            ('SHL32((word32_t)gp, 14)', 'lum_wrap_shift32(gp, 14)'),
            *[(f'SSHL64(numerator,{shift})', f'lum_wrap_shift64(numerator, {shift})') for shift in (9, 14)],
            ('SHL64(numerator, numeratorNorm),shiftedDenominator',
             'lum_wrap_shift64(numerator, numeratorNorm),shiftedDenominator', 2),
            ('SHL((word32_t)(DIV64(SHL64(numerator, numeratorNorm), denominator)), 9-numeratorNorm)',
             'lum_wrap_shift32((word32_t)(DIV64(lum_wrap_shift64(numerator, numeratorNorm), denominator)), 9-numeratorNorm)'),
            ('SHL((word32_t)(DIV64(SHL64(numerator, numeratorNorm), denominator)), 14-numeratorNorm)',
             'lum_wrap_shift32((word32_t)(DIV64(lum_wrap_shift64(numerator, numeratorNorm), denominator)), 14-numeratorNorm)'),
        ],
        'vad.c': [
            *[(f'SUB32(g729Log2_Q0Q16({energy}), (((int32_t)autoCorrelationCoefficientsScale)<<16))',
               f'SUB32(g729Log2_Q0Q16({energy}), (int32_t)autoCorrelationCoefficientsScale * INT32_C(65536))')
              for energy in ('autoCorrelationCoefficients[0]+1', 'acc')],
            ('MAC16_32_Q14(acc, lowBandFilter[i], autoCorrelationCoefficients[i])',
             'lum_wrap_mac_q(acc, lowBandFilter[i], autoCorrelationCoefficients[i], 14)'),
        ],
        'dtx.c': [
            ('(int32_t)(residualEnergyScale<<16)', '((int32_t)residualEnergyScale * INT32_C(65536))'),
            ('SHL(LPCoefficients[j-1],9)', '((int32_t)LPCoefficients[j-1] * INT32_C(512))'),
        ],
    }
    for filename, edits in replacements.items():
        path = tree / 'src' / filename
        source = path.read_text(encoding='utf-8')
        prefix = ''
        if filename == 'LSPQuantization.c':
            # The same expressions appear in a separate noise quantizer.
            start = source.index('void LSPQuantization(')
            prefix, source = source[:start], source[start:]
        for edit in edits:
            source = replace(source, *edit)
        source = prefix + source
        if 'lum_wrap_' in source:
            source = replace(source, '#include "basicOperationsMacros.h"',
                             '#include "basicOperationsMacros.h"\n#include "fixed_wrap.h"')
        path.write_text(source, encoding='utf-8')
    path = tree / 'src' / 'fixedCodebookSearch.c'
    source = add_fused_phi(path.read_text(encoding='utf-8'))
    source = add_pulse_top_two(source)
    source = add_fixed_g1_rcm(source)
    source = hoist_fixed_track_energy(source, row_access=True)
    source = '''#ifdef LUM_PULSE_PAIRS
#include "pulse_pairs_avx2.h"
#endif
#ifdef LUM_PULSE_SEED_COUNTER
static _Thread_local LumPulseSeedCounts pulse_seed_counts;
void lum_fixed_pulse_seed_counts(uint64_t *passes, uint64_t *seeded, uint64_t *replays, uint64_t *scalar_candidates) {
    *passes = pulse_seed_counts.passes;
    *seeded = pulse_seed_counts.seeded;
    *replays = pulse_seed_counts.replays;
    *scalar_candidates = pulse_seed_counts.scalar_candidates;
}
#endif
#if defined(LUM_PULSE_GRAM_POSITIVE) || defined(LUM_PULSE_PASS_COUNTER)
#include "pulse_gram_positive.h"
#endif
#ifdef LUM_PULSE_PASS_COUNTER
#include "pulse_pass_observation.h"
static _Thread_local LumPulsePassCounts pulse_pass_counts;
LumPulsePassCounts lum_fixed_pulse_pass_counts(void) {
    return pulse_pass_counts;
}
#endif
#ifdef LUM_PULSE_GRAM_COUNTER
static _Thread_local uint64_t pulse_subframes_offered, pulse_subframes_certified;
void lum_fixed_pulse_gram_counts(uint64_t *offered, uint64_t *certified) {
    *offered = pulse_subframes_offered;
    *certified = pulse_subframes_certified;
}
#endif
#ifdef LUM_PULSE_BOUNDS_COUNTER
static _Thread_local uint64_t pulse_rows_offered, pulse_rows_pruned;
void lum_fixed_pulse_bound_counts(uint64_t *offered, uint64_t *pruned) {
    *offered = pulse_rows_offered;
    *pruned = pulse_rows_pruned;
}
#endif
#ifdef LUM_FIXED_TARGET_AVX2
#include "fixed_target_avx2.h"
#endif
''' + source
    target_header = '\t/* compute on 32 bits and get the maximum */'
    source = replace(source, target_header, target_header + '''
#ifdef LUM_FIXED_TARGET_AVX2
\t_Static_assert(L_SUBFRAME == LUM_FIXED_SIZE, "Fixed target size must match the codec subframe");
\tconst int use_fixed_target_avx2 = __builtin_cpu_supports("avx2");
\tif (use_fixed_target_avx2) lum_fixed_target_avx2(fixedCodebookTargetSignal, impulseResponse, correlationSignal32);
#endif''')
    target_dot = '''\t\tcorrelationSignal32[n] = 0;
\t\tfor (i=n; i<L_SUBFRAME; i++) {
\t\t\tcorrelationSignal32[n] = MAC16_16(correlationSignal32[n], fixedCodebookTargetSignal[i], impulseResponse[i-n]);
\t\t}'''
    source = replace(source, target_dot, '''#ifdef LUM_FIXED_TARGET_AVX2
\t\tif (!use_fixed_target_avx2) {
#endif
''' + target_dot + '''
#ifdef LUM_FIXED_TARGET_AVX2
\t\t}
#endif''')
    diagonal = '\t/* first compute the diagonal Phi(x,x)'
    search, matrix = source.split(diagonal, 1)
    matrix = replace(matrix, '\t\tacc = MAC16_16(acc, impulseResponse[i], impulseResponse[i]); /* impulseResponse in Q12 -> acc in Q24 */', '''#ifdef LUM_PULSE_GRAM_POSITIVE
\t\tconst int32_t sample = impulseResponse[i];
\t\texact_energy += (uint32_t)(sample * sample);
\t\tconst int32_t acc = lum_signed32((uint32_t)exact_energy);
#else
\t\tacc = MAC16_16(acc, impulseResponse[i], impulseResponse[i]); /* impulseResponse in Q12 -> acc in Q24 */
#endif''')
    source = replace(search, '\tword32_t acc = 0;\n\tuint16_t PhiScaling', '''#ifdef LUM_PULSE_GRAM_POSITIVE
\tuint64_t exact_energy = 0;
#else
\tword32_t acc = 0;
#endif
\tuint16_t PhiScaling''') + diagonal + matrix
    normalize = '\t/* correlationSignal -> absolute value and get sign'
    source = replace(source, normalize, '''#ifdef LUM_PULSE_GRAM_POSITIVE
\t*positive_energies = lum_pulse_gram_energy_positive(exact_energy, impulseResponse[0], PhiScaling);
#endif
''' + normalize)
    anchor = '\tcomputeImpulseResponseCorrelationMatrix(impulseResponse, correlationSignal, correlationSignalSign, Phi);'
    source = replace(source, anchor, '''#ifdef LUM_PULSE_PAIRS
\tconst int use_pulse_pairs = __builtin_cpu_supports("avx2");
#ifdef LUM_PULSE_GRAM_POSITIVE
\tint positive_energies;
#endif
#ifdef LUM_PHI_COMPACT
\tconst word32_t (*track_blocks)[8][8] = Phi.blocks;
#else
\tword32_t track_blocks[2][8][8];
#endif
#ifdef LUM_PULSE_BOUNDS
\tLumPulseRange track_ranges[2][8];
#endif
#endif
#ifdef LUM_PHI_COMPACT
\tcomputeImpulseResponseCorrelationMatrix(impulseResponse, correlationSignal, correlationSignalSign, &Phi LUM_PHI_GRAM_ARGUMENT);
#elif defined(LUM_PULSE_PAIRS_DIRECT)
\tcomputeImpulseResponseCorrelationMatrix(impulseResponse, correlationSignal, correlationSignalSign, Phi,
\t                                        use_pulse_pairs ? track_blocks : 0 LUM_PHI_GRAM_ARGUMENT);
#else
\tcomputeImpulseResponseCorrelationMatrix(impulseResponse, correlationSignal, correlationSignalSign, Phi LUM_PHI_GRAM_ARGUMENT);
#ifdef LUM_PULSE_PAIRS
#ifdef LUM_PULSE_BOUNDS
\tif (use_pulse_pairs) lum_pack_pulse_tracks_with_ranges(Phi, track_blocks, track_ranges);
#else
\tif (use_pulse_pairs) lum_pack_pulse_tracks(Phi, track_blocks);
#endif
#endif
#endif''')
    peak_search = '\t\ttrack_peaks[track-2] = lum_pulse_top_two(correlationSignal, track);'
    source = replace(source, peak_search, peak_search + '''
#ifdef LUM_PULSE_PASS_COUNTER
\tint32_t pass_maxima[3] = {0};
\tint32_t energy_floor = 0;
\tif (use_pulse_pairs && lum_pulse_gram_tracks_ready(track_peaks) &&
\t    lum_pulse_pass_maxima(correlationSignal, pass_maxima)) {
\t\tuint64_t total = 0;
\t\tfor (int k = 0; k < L_SUBFRAME; ++k) {
\t\t\tconst int32_t sample = impulseResponse[k];
\t\t\ttotal += (uint32_t)(sample * sample);
\t\t}
\t\tconst uint64_t diagonal = total >> 1;
\t\tconst uint64_t scale_argument = 2 * diagonal + UINT64_C(0x3333333);
\t\tif (diagonal <= UINT64_C(0x6666666))
\t\t\tenergy_floor = lum_pulse_gram_energy_floor(total, impulseResponse[0], 0);
\t\telse if (scale_argument <= INT32_MAX)
\t\t\tenergy_floor = lum_pulse_gram_energy_floor(total, impulseResponse[0],
\t\t\t                                          3 - countLeadingZeros((word32_t)scale_argument));
\t}
#endif
#ifdef LUM_PULSE_GRAM_POSITIVE
\tpositive_energies = positive_energies && lum_pulse_gram_tracks_ready(track_peaks);
#ifdef LUM_PULSE_GRAM_COUNTER
\tif (use_pulse_pairs) {
\t\t++pulse_subframes_offered;
\t\tpulse_subframes_certified += positive_energies;
\t}
#endif
#endif''')
    pair_search = '\t\t\tenergyM2M3Max = m3TrackEnergy;'
    source = replace(source, pair_search, pair_search + '''
#ifdef LUM_PULSE_PASS_COUNTER
\t\t\tconst int observed = use_pulse_pairs && (m3Base != 3 || mIndex != 0);
\t\t\tconst int eligible = observed && energy_floor > 0 && correlationSquareMax >= 0 && energyMax > 0;
\t\t\tconst int would_skip = eligible && lum_pulse_pass_cannot_win(energy_floor, correlationM2M3Max,
\t\t\t\tpass_maxima[mSwitch[mIndex][2]], pass_maxima[mSwitch[mIndex][3]], correlationSquareMax, energyMax);
#endif''')
    global_merge = '\t\t\t/* check with currently selected indexes if this one is better */'
    source = replace(source, global_merge, '''#ifdef LUM_PULSE_PASS_COUNTER
\t\t\tif (observed) {
\t\t\t\tconst int won = MULT32_32(energyMax, m3TrackCorrelationSquare) >
\t\t\t\t                MULT32_32(m3TrackEnergy, correlationSquareMax);
\t\t\t\t++pulse_pass_counts.offered;
\t\t\t\tpulse_pass_counts.eligible += eligible;
\t\t\t\tpulse_pass_counts.would_skip += would_skip;
\t\t\t\tpulse_pass_counts.failed_audit += would_skip && won;
\t\t\t\tpulse_pass_counts.eligible_nonwinners += eligible && !won;
\t\t\t}
#endif
''' + global_merge)
    anchor = '\t\t\tfor (i=mSwitch[mIndex][2]; i<L_SUBFRAME; i+=5) { /* test the 8 possibilities for m0 track */'
    source = replace(source, anchor, '''#ifdef LUM_PULSE_PAIRS
\t\t\tif (use_pulse_pairs) {
\t\t\t\tconst int row_start = mSwitch[mIndex][2], col_start = mSwitch[mIndex][3];
\t\t\t\tword32_t row_energy[8];
\t\t\t\tword16_t row_corr[8], col_corr[8];
\t\t\t\tfor (int k = 0; k < 8; ++k) {
\t\t\t\t\ti = row_start + 5*k; j = col_start + 5*k;
\t\t\t\t\trow_corr[k] = ADD16(correlationM2M3Max, correlationSignal[i]);
\t\t\t\t\tcol_corr[k] = correlationSignal[j];
\t\t\t\t\trow_energy[k] = ADD32(energyM2M3Max, ADD32(Phi[i][i], ADD32(Phi[i][m2], Phi[i][m3])));
\t\t\t\t}
\t\t\t\tLumPulseWinner init = { m3TrackCorrelationSquare, m3TrackEnergy, m0, m1 };
#if defined(LUM_PULSE_BOUNDS_COUNTER)
\t\t\t\tunsigned pruned = 0;
\t\t\t\tconst LumPulseWinner best = lum_pulse_pairs_bounded_count_avx2(row_corr, col_corr, row_energy, energyM1Base,
\t\t\t\t\ttrack_blocks[row_start], row_start, col_start, init, track_ranges[row_start], &pruned);
\t\t\t\tpulse_rows_offered += 8;
\t\t\t\tpulse_rows_pruned += pruned;
#elif defined(LUM_PULSE_BOUNDS)
\t\t\t\tconst LumPulseWinner best = lum_pulse_pairs_bounded_avx2(row_corr, col_corr, row_energy, energyM1Base,
\t\t\t\t\ttrack_blocks[row_start], row_start, col_start, init, track_ranges[row_start]);
#elif defined(LUM_PULSE_GRAM_POSITIVE)
\t\t\t\tconst LumPulseWinner best = lum_pulse_pairs_gram_avx2(row_corr, col_corr, row_energy, energyM1Base,
\t\t\t\t\ttrack_blocks[row_start], row_start, col_start, init, positive_energies);
#elif defined(LUM_PULSE_GLOBAL_SEED) || defined(LUM_PULSE_SEED_COUNTER)
#ifdef LUM_PULSE_GLOBAL_SEED
\t\t\t\tconst LumPulseWinner global = { correlationSquareMax, energyMax, m0, m1 };
\t\t\t\tconst LumPulseWinner *seed = &global;
#else
\t\t\t\tconst LumPulseWinner *seed = 0;
#endif
#ifdef LUM_PULSE_SEED_COUNTER
\t\t\t\tLumPulseSeedCounts *counts = &pulse_seed_counts;
#else
\t\t\t\tLumPulseSeedCounts *counts = 0;
#endif
\t\t\t\tconst LumPulseWinner best = lum_pulse_pairs_seeded_avx2(row_corr, col_corr, row_energy, energyM1Base,
\t\t\t\t\ttrack_blocks[row_start], row_start, col_start, init, seed, counts);
#else
\t\t\t\tconst LumPulseWinner best = lum_pulse_pairs_avx2(row_corr, col_corr, row_energy, energyM1Base,
\t\t\t\t\ttrack_blocks[row_start], row_start, col_start, init, LUM_PULSE_FIRST);
#endif
\t\t\t\tm3TrackCorrelationSquare = best.square; m3TrackEnergy = best.energy;
\t\t\t\tm0 = best.row; m1 = best.column;
\t\t\t} else
#endif
''' + anchor)
    search, matrix = source.split('\t/* first compute the diagonal Phi(x,x)', 1)
    search, reads = re.subn(r'Phi\[(i|j|m2|m3|currentM2)\]\[(i|j|m2|m3|currentM2)\]',
                            r'LUM_PHI_VALUE(\1, \2)', search)
    if reads != 17:
        raise RuntimeError(f'Unexpected number of fixed-codebook Phi reads: {reads}')
    source = search + '\t/* first compute the diagonal Phi(x,x)' + matrix
    path.write_text(source, encoding='utf-8')
    path = tree / 'src' / 'findOpenLoopPitchDelay.c'
    source = path.read_text(encoding='utf-8')
    source = '''#ifdef LUM_PITCH_PARALLEL
#include "pitch_candidate_parallel.h"
#endif
''' + source
    anchor = '\tword32_t correlationMax = MININT32;'
    source = replace(source, anchor, anchor + '''
#ifdef LUM_PITCH_PARALLEL
#ifdef LUM_PITCH_WIDE
\tif (pitch_has_avx512())
#else
\tif (__builtin_cpu_supports("avx2"))
#endif
\t\treturn LUM_PITCH_PARALLEL(index, inputSignal, rangeOpen, rangeClose, step);
#endif''')
    path.write_text(source, encoding='utf-8')

def main():
    V.mkdir(exist_ok=True); base=V/'bcg729-baseline'; candidate=V/'bcg729-candidate'; archive=V/'bcg729.zip'
    if not base.exists():
        if not archive.exists():
            print('Baixando bcg729 1.1.1 commit '+SHA,flush=True)
            tmp=archive.with_suffix('.tmp'); urllib.request.urlretrieve(URL,tmp); tmp.replace(archive)
        with zipfile.ZipFile(archive) as z:
            root=f'bcg729-{SHA}/'; members=z.infolist()
            if not members or not all(m.filename.startswith(root) and '..' not in pathlib.PurePosixPath(m.filename).parts for m in members): raise RuntimeError('Archive does not match pinned commit')
            z.extractall(V)
        (V/f'bcg729-{SHA}').rename(base)
    if not (base/'src/encoder.c').exists(): raise RuntimeError('Missing upstream encoder')
    patch(base,candidate)
    make_fixed_wrap(base,V/'bcg729-fixed-wrap')
    profile=V/'bcg729-profile'
    if profile.exists():shutil.rmtree(profile)
    shutil.copytree(base,profile)
    instrument(profile)
    print('Baseline preservado; candidato gerado. '+SHA)
if __name__=='__main__': main()
