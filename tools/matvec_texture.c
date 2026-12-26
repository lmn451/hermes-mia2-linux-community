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
      "uniform highp sampler2D values;\n"
      "layout(r32f,binding=0) writeonly uniform highp image2D Y;\n"
      "void main(){uint i=gl_GlobalInvocationID.x; highp float v=0.; for(uint "
      "j=0u;j<128u;j++)v+=texelFetch(values,ivec2(j,i),0).r*texelFetch(values,"
      "ivec2(j,64),0).r;imageStore(Y,ivec2(i,0),vec4(v));}";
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
  GLuint tex;
  glGenTextures(1, &tex);
  glBindTexture(GL_TEXTURE_2D, tex);
  glTexStorage2D(GL_TEXTURE_2D, 1, GL_R32F, 64, 1);
  glBindImageTexture(0, tex, 0, GL_FALSE, 0, GL_WRITE_ONLY, GL_R32F);
  GLuint input;
  glGenTextures(1, &input);
  glBindTexture(GL_TEXTURE_2D, input);
  glTexStorage2D(GL_TEXTURE_2D, 1, GL_R32F, 128, 65);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
  glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
  glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, 128, 64, GL_RED, GL_FLOAT, a);
  glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 64, 128, 1, GL_RED, GL_FLOAT, x);
  glDispatchCompute(2, 1, 1);
  glMemoryBarrier(GL_FRAMEBUFFER_BARRIER_BIT);
  if (getenv("SYNC_GPU"))
    glFinish();

  GLuint fb;
  glGenFramebuffers(1, &fb);
  glBindFramebuffer(GL_FRAMEBUFFER, fb);
  glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D,
                         tex, 0);
  CHECK(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
  float rgba[256], out[64];
  glReadPixels(0, 0, 64, 1, GL_RGBA, GL_FLOAT, rgba);
  for (int k = 0; k < 64; k++)
    out[k] = rgba[4 * k];
  CHECK(glGetError() == GL_NO_ERROR);
  int bad = 0;
  for (int i = 0; i < 64; i++) {

    if (!isfinite(out[i]) || out[i] != ref[i]) {
      if (bad < 4)
        printf("row=%d expected=%a actual=%a\n", i, ref[i], out[i]);
      bad++;
    }
  }
  printf("bad=%d\n", bad);
  glDeleteFramebuffers(1, &fb);
  glDeleteTextures(1, &tex);
  glDeleteTextures(1, &input);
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
