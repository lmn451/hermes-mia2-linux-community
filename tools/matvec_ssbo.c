#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES3/gl31.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(x)                                                               \
  do {                                                                         \
    if (!(x)) {                                                                \
      fprintf(stderr, "failed at line %d\n", __LINE__);                        \
      return 1;                                                                \
    }                                                                          \
  } while (0)
int main(int argc, char **argv) {
  CHECK(argc == 2);
  int sim = !strcmp(argv[1], "--software-test");
  CHECK(sim || !strcmp(argv[1], "--adreno-test"));
  EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  CHECK(eglInitialize(d, NULL, NULL));
  CHECK(eglBindAPI(EGL_OPENGL_ES_API));
  EGLint conf[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE,
                   EGL_OPENGL_ES3_BIT_KHR, EGL_NONE};
  EGLConfig cfg;
  EGLint n;
  CHECK(eglChooseConfig(d, conf, &cfg, 1, &n) && n == 1);
  EGLint attr[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
  EGLContext ctx = eglCreateContext(d, cfg, EGL_NO_CONTEXT, attr);
  CHECK(ctx != EGL_NO_CONTEXT);
  EGLint pa[] = {EGL_WIDTH, 1, EGL_HEIGHT, 1, EGL_NONE};
  EGLSurface surf = eglCreatePbufferSurface(d, cfg, pa);
  CHECK(surf != EGL_NO_SURFACE && eglMakeCurrent(d, surf, surf, ctx));
  const char *r = (const char *)glGetString(GL_RENDERER);
  CHECK(r);
  printf("%s · %s\n", r, glGetString(GL_VERSION));
  if (sim) {
    CHECK(strstr(r, "llvmpipe") || strstr(r, "softpipe"));
  } else {
    CHECK(strstr(r, "FD512") || strstr(r, "Adreno (TM) 512") ||
          strstr(r, "Adreno 512"));
  }
  GLint major, minor;
  glGetIntegerv(GL_MAJOR_VERSION, &major);
  glGetIntegerv(GL_MINOR_VERSION, &minor);
  CHECK(major > 3 || (major == 3 && minor >= 1));
  const char *src =
      "#version 310 es\nlayout(local_size_x=32) in;\n"
      "layout(std430,binding=0) readonly buffer A {highp float a[];};\n"
      "layout(std430,binding=1) readonly buffer X {highp float x[];};\n"
      "layout(std430,binding=2) writeonly buffer Y {highp float y[];};\n"
      "void main(){uint i=gl_GlobalInvocationID.x; highp float v=0.; for(uint "
      "j=0u;j<128u;j++)v+=a[i*128u+j]*x[j];y[i]=v;}";
  GLuint shader = glCreateShader(GL_COMPUTE_SHADER);
  glShaderSource(shader, 1, &src, NULL);
  glCompileShader(shader);
  GLint ok;
  glGetShaderiv(shader, GL_COMPILE_STATUS, &ok);
  if (!ok) {
    char buf[1024];
    glGetShaderInfoLog(shader, sizeof buf, NULL, buf);
    puts(buf);
    return 1;
  }
  GLuint prog = glCreateProgram();
  glAttachShader(prog, shader);
  glLinkProgram(prog);
  glGetProgramiv(prog, GL_LINK_STATUS, &ok);
  CHECK(ok);
  glUseProgram(prog);
  float a[64 * 128], x[128], ref[64] = {0};
  for (int j = 0; j < 128; j++)
    x[j] = ((j % 7) - 3) * 0.125f;
  for (int i = 0; i < 64; i++)
    for (int j = 0; j < 128; j++) {
      int k = i * 128 + j;
      a[k] = (((k * 13) % 31) - 15) * 0.0625f;
      ref[i] += a[k] * x[j];
    }
  float sentinel[64];
  for (int i = 0; i < 64; i++)
    sentinel[i] = -9999.f;
  GLuint buffers[3];
  glGenBuffers(3, buffers);
  for (int i = 0; i < 3; i++) {
    glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffers[i]);
    glBufferData(GL_SHADER_STORAGE_BUFFER,
                 i == 0   ? sizeof a
                 : i == 1 ? sizeof x
                          : sizeof ref,
                 i == 0   ? a
                 : i == 1 ? x
                          : sentinel,
                 GL_STATIC_DRAW);
    glBindBufferBase(GL_SHADER_STORAGE_BUFFER, i, buffers[i]);
  }
  CHECK(glGetError() == GL_NO_ERROR);
  glDispatchCompute(2, 1, 1);
  glMemoryBarrier(GL_BUFFER_UPDATE_BARRIER_BIT);
  if (getenv("SYNC_GPU"))
    glFinish();
  glBindBuffer(GL_SHADER_STORAGE_BUFFER, buffers[2]);
  const float *out = glMapBufferRange(GL_SHADER_STORAGE_BUFFER, 0, sizeof ref,
                                      GL_MAP_READ_BIT);
  CHECK(out && glGetError() == GL_NO_ERROR);
  int bad = 0, untouched = 0;
  for (int i = 0; i < 64; i++) {
    if (out[i] == sentinel[i])
      untouched++;
    if (!isfinite(out[i]) || out[i] != ref[i]) {
      if (bad < 4)
        printf("row=%d expected=%a actual=%a\n", i, ref[i], out[i]);
      bad++;
    }
  }
  printf("bad=%d untouched=%d\n", bad, untouched);
  CHECK(glUnmapBuffer(GL_SHADER_STORAGE_BUFFER));
  glDeleteBuffers(3, buffers);
  glDeleteProgram(prog);
  glDeleteShader(shader);
  eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
  eglDestroyContext(d, ctx);
  eglDestroySurface(d, surf);
  eglTerminate(d);
  if (bad)
    return 2;
  puts("PASS matvec 64x128, 64 results matched CPU");
  return 0;
}
