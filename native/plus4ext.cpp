// plus4ext.cpp -- extra C API for driving plus4emu from Python.
//
// Built as one translation unit together with upstream plus4lib/plus4api.cpp,
// so the resulting shared library exports both the original Plus4VM_* API and
// the Plus4X_* functions below:
//   - exact cycle stepping (TED single clock cycles, ~886 kHz PAL)
//   - stop on breakpoint
//   - capture of the emulated screen as 384x288 RGB, also mid-frame
//   - capture of the sound output to a memory buffer

#include "plus4api.cpp"
#include <cstdlib>
#include <cstring>

#ifdef WIN32
#include "system.hpp"
// dotconf.c (needed by the file I/O code) calls this C wrapper, which
// upstream defines in cfg_db.cpp, a file we do not build.
extern "C" std::FILE *Plus4Emu_fileOpen(const char *name, const char *mode)
{
  return Plus4Emu::fileOpen(name, mode);
}
#endif

#define P4X_WIDTH   384
#define P4X_HEIGHT  288
#define P4X_BYTES   (P4X_WIDTH * P4X_HEIGHT * 3)

struct Plus4X {
  Plus4VM           *vm;
  Plus4VideoDecoder *vd;
  uint64_t          frameCount;
  int               bpHit, bpContext, bpType, bpAddr, bpValue;
  int               audioCapture;
  int16_t           *audioBuf;
  size_t            audioLen, audioCap;
  uint8_t           work[P4X_BYTES];        // frame being drawn
  uint8_t           last[P4X_BYTES];        // last completed frame
};

static void lineCallback(void *userData, int lineNum,
                         const Plus4VideoLineData *lineData)
{
  Plus4X  *x = static_cast<Plus4X *>(userData);
  int     y = lineNum >> 1;
  if (lineNum < 0 || y >= P4X_HEIGHT)
    return;
  Plus4VideoDecoder_DecodeLine(x->vd, &(x->work[y * P4X_WIDTH * 3]),
                               P4X_WIDTH, 1, lineData);
}

static void frameCallback(void *userData)
{
  Plus4X  *x = static_cast<Plus4X *>(userData);
  std::memcpy(x->last, x->work, P4X_BYTES);
  x->frameCount++;
}

static void audioCallback(void *userData, const int16_t *buf, size_t n)
{
  Plus4X  *x = static_cast<Plus4X *>(userData);
  if (!x->audioCapture)
    return;
  if (x->audioLen + n > x->audioCap) {
    size_t  newCap = x->audioCap * 2 + n + 65536;
    void    *p = std::realloc(x->audioBuf, newCap * sizeof(int16_t));
    if (!p)
      return;
    x->audioBuf = static_cast<int16_t *>(p);
    x->audioCap = newCap;
  }
  std::memcpy(x->audioBuf + x->audioLen, buf, n * sizeof(int16_t));
  x->audioLen += n;
}

static void breakPointCallback(void *userData, int debugContext, int type,
                               uint16_t addr, uint8_t value)
{
  Plus4X  *x = static_cast<Plus4X *>(userData);
  if (!x->bpHit) {
    x->bpHit = 1;
    x->bpContext = debugContext;
    x->bpType = type;
    x->bpAddr = addr;
    x->bpValue = value;
  }
  x->vm->getVM().requestStop();
}

extern "C" PLUS4EMU_EXPORT void Plus4X_Destroy(Plus4X *x)
{
  if (!x)
    return;
  if (x->vm)
    Plus4VM_Destroy(x->vm);
  if (x->vd)
    Plus4VideoDecoder_Destroy(x->vd);
  std::free(x->audioBuf);
  delete x;
}

extern "C" PLUS4EMU_EXPORT Plus4X * Plus4X_Create(void)
{
  Plus4X  *x = new(std::nothrow) Plus4X;
  if (!x)
    return 0;
  std::memset(x, 0, sizeof(Plus4X));
  x->vm = Plus4VM_Create();
  x->vd = Plus4VideoDecoder_Create(&lineCallback, &frameCallback, x);
  if (!x->vm || !x->vd) {
    Plus4X_Destroy(x);
    return 0;
  }
  Plus4VideoDecoder_UpdatePalette(x->vd, 0, 16, 8, 0);
  Plus4VM_SetVideoOutputCallback(x->vm, &Plus4VideoDecoder_VideoCallback,
                                 x->vd);
  Plus4VM_SetBreakPointCallback(x->vm, &breakPointCallback, x);
  Plus4VM_SetAudioOutputCallback(x->vm, &audioCallback, x);
  return x;
}

extern "C" PLUS4EMU_EXPORT Plus4VM * Plus4X_GetVM(Plus4X *x)
{
  return x->vm;
}

extern "C" PLUS4EMU_EXPORT Plus4VideoDecoder * Plus4X_GetVideoDecoder(
    Plus4X *x)
{
  return x->vd;
}

// Run 'nCycles' single clock cycles, or until a breakpoint is hit.
// Returns the number of cycles run, or -1 on error.
extern "C" PLUS4EMU_EXPORT int64_t Plus4X_RunCycles(Plus4X *x,
                                                    uint64_t nCycles)
{
  x->bpHit = 0;
  try {
    return int64_t(x->vm->getVM().runCycles(nCycles));
  }
  catch (std::exception& e) {
    x->vm->setLastErrorMessage(e.what());
    return -1;
  }
}

extern "C" PLUS4EMU_EXPORT uint64_t Plus4X_GetCycleCounter(Plus4X *x)
{
  return x->vm->getVM().getCycleCounter();
}

extern "C" PLUS4EMU_EXPORT uint64_t Plus4X_GetFrameCount(Plus4X *x)
{
  return x->frameCount;
}

// Returns 1 if the last Plus4X_RunCycles() call stopped at a breakpoint, and
// stores context, type, address and value in out[0..3].
extern "C" PLUS4EMU_EXPORT int Plus4X_GetBreakPoint(Plus4X *x, int *out)
{
  out[0] = x->bpContext;
  out[1] = x->bpType;
  out[2] = x->bpAddr;
  out[3] = x->bpValue;
  return x->bpHit;
}

extern "C" PLUS4EMU_EXPORT void Plus4X_GetScreenSize(int *w, int *h)
{
  *w = P4X_WIDTH;
  *h = P4X_HEIGHT;
}

// Draw the part of the current line that has been output so far onto 'buf'.
static void drawPartialLine(Plus4X *x, uint8_t *buf)
{
  Plus4VideoDecoder_& vd = *(x->vd);
  const Plus4VideoLineData_& l = vd.lineBuffer;
  int     y = (vd.curLine - 2) >> 1;
  if (vd.curLine < 2 || y >= P4X_HEIGHT || l.nBytes == 0)
    return;
  uint8_t flags = uint8_t(((l.flags & 0x80) >> 2) | ((~vd.curLine) & 2));
  if (vd.displayParameters.ntscMode)
    flags = flags | 0x10;
  uint8_t   *out = buf + y * P4X_WIDTH * 3;
  const uint8_t *p = l.buf;
  const uint8_t *endp = l.buf + l.nBytes;
  uint32_t  px[4];
  for (int i = 0; i + 4 <= P4X_WIDTH && p < endp; i += 4) {
    p += vd.colormap.convertFourPixels(px, p, flags);
    for (int j = 0; j < 4; j++, out += 3) {
      out[0] = uint8_t(px[j] >> 16);
      out[1] = uint8_t(px[j] >> 8);
      out[2] = uint8_t(px[j]);
    }
  }
}

// Copy the screen as packed RGB (P4X_WIDTH * P4X_HEIGHT * 3 bytes) to 'buf'.
// If 'live' is non-zero, the frame currently being drawn is returned, up to
// the current beam position; the rest is still the previous frame.
extern "C" PLUS4EMU_EXPORT void Plus4X_GetScreen(Plus4X *x, uint8_t *buf,
                                                 int live)
{
  std::memcpy(buf, live ? x->work : x->last, P4X_BYTES);
  if (live)
    drawPartialLine(x, buf);
}

// Start (non-zero) or stop capturing sound output to the memory buffer.
extern "C" PLUS4EMU_EXPORT void Plus4X_SetAudioCapture(Plus4X *x, int enable)
{
  x->audioCapture = enable;
}

// Move up to 'maxSamples' captured samples (mono, 16-bit) to 'buf'; with a
// NULL 'buf', only returns the number of samples available.
extern "C" PLUS4EMU_EXPORT size_t Plus4X_ReadAudio(Plus4X *x, int16_t *buf,
                                                   size_t maxSamples)
{
  if (!buf)
    return x->audioLen;
  size_t  n = (x->audioLen < maxSamples ? x->audioLen : maxSamples);
  std::memcpy(buf, x->audioBuf, n * sizeof(int16_t));
  std::memmove(x->audioBuf, x->audioBuf + n,
               (x->audioLen - n) * sizeof(int16_t));
  x->audioLen -= n;
  return n;
}
