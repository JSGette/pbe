/* Test-only Linux libc fault shim: arm only after successful pack fsync. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/uio.h>
static _Atomic int armed=0;
static _Atomic int pack_written=0;
static int target(int fd,int pack){
 char name[64],path[4096];snprintf(name,sizeof(name),"/proc/self/fd/%d",fd);
 ssize_t n=readlink(name,path,sizeof(path)-1);if(n<0)return 0;path[n]=0;
 if(pack)return strstr(path,"/pack-")!=NULL;
 const char *suffix=getenv("PBE_ENOSPC_SUFFIX");return suffix&&strlen(path)>=strlen(suffix)&&strcmp(path+strlen(path)-strlen(suffix),suffix)==0;
}
static int deny(int fd){if(atomic_load(&armed)&&target(fd,0)){errno=ENOSPC;return 1;}return 0;}
static ssize_t saw(int fd,ssize_t result){if(result>0&&target(fd,1))atomic_store(&pack_written,1);return result;}
ssize_t write(int fd,const void *buf,size_t n){if(deny(fd))return -1;ssize_t(*next)(int,const void*,size_t)=dlsym(RTLD_NEXT,"write");return saw(fd,next(fd,buf,n));}
ssize_t pwrite(int fd,const void *buf,size_t n,off_t off){if(deny(fd))return -1;ssize_t(*next)(int,const void*,size_t,off_t)=dlsym(RTLD_NEXT,"pwrite");return saw(fd,next(fd,buf,n,off));}
ssize_t pwrite64(int fd,const void *buf,size_t n,off64_t off){if(deny(fd))return -1;ssize_t(*next)(int,const void*,size_t,off64_t)=dlsym(RTLD_NEXT,"pwrite64");return saw(fd,next(fd,buf,n,off));}
ssize_t writev(int fd,const struct iovec *iov,int n){if(deny(fd))return -1;ssize_t(*next)(int,const struct iovec*,int)=dlsym(RTLD_NEXT,"writev");return saw(fd,next(fd,iov,n));}
ssize_t pwritev(int fd,const struct iovec *iov,int n,off_t off){if(deny(fd))return -1;ssize_t(*next)(int,const struct iovec*,int,off_t)=dlsym(RTLD_NEXT,"pwritev");return saw(fd,next(fd,iov,n,off));}
int fsync(int fd){int(*next)(int)=dlsym(RTLD_NEXT,"fsync");int r=next(fd);if(r==0&&atomic_load(&pack_written)&&target(fd,1))atomic_store(&armed,1);return r;}
int fdatasync(int fd){int(*next)(int)=dlsym(RTLD_NEXT,"fdatasync");int r=next(fd);if(r==0&&atomic_load(&pack_written)&&target(fd,1))atomic_store(&armed,1);return r;}
