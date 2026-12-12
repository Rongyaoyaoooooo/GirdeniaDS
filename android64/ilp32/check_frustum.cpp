// Standalone on-device QA. Drive the packaged worker's actual frame pipe and
// sample the composed upper panel while the worker waits for the next input.
#include <arpa/inet.h>
#include <cstdio>
#include <initializer_list>
#include <cstdlib>
#include <cstdint>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>
int main(int argc,char** argv) {
    if(argc!=4) return 1;
    constexpr int bytes=(1280*768+320*192)*4;
    int fd=open("frame.bin",O_RDWR|O_CREAT|O_TRUNC,0600), in[2], out[2];
    if(fd<0 || ftruncate(fd,bytes) || pipe(in) || pipe(out)) return 2;
    auto image=(uint32_t*)mmap(nullptr,bytes,PROT_READ,MAP_SHARED,fd,0);
    if(image==MAP_FAILED) return 3;
    close(fd);
    pid_t child=fork();
    if(child<0) return 4;
    if(!child) {
        dup2(in[0],0); dup2(out[1],1);
        for(int f: {in[0],in[1],out[0],out[1]}) close(f);
        setenv("RGDDS_VIDEO_FILE","frame.bin",1);
        execl("./worker","worker",argv[1],"slot.sav","--interactive",nullptr);
        _exit(90);
    }
    close(in[0]); close(out[1]);
    FILE *src=fdopen(out[0],"rb"), *pad=fopen("input.pad","rb"), *dst=fopen("samples.bin","wb");
    if(!src || !pad || !dst) return 5;
    unsigned first=atoi(argv[2]), interval=atoi(argv[3]);
    uint32_t header[4], keys[4], pixels[192][320];
    char audio[6400];
    if(fread(header,16,1,src)!=1 || ntohl(header[0])!=0x534d3635) return 6;
    unsigned f=0;
    for(;fread(keys,16,1,pad)==1;f++) {
        if(write(in[1],keys,16)!=16 || fread(header,16,1,src)!=1) return 7;
        uint32_t flags=ntohl(header[3]);
        if((flags&0xfffffff)!=f+1 || fread(audio,flags&0x40000000?6400:3200,1,src)!=1) return 8;
        if(f<first || (f-first)%interval) continue;
        const bool swapped=(flags&0x20000000)!=0;
        const int scale=swapped ? 1 : (flags&0x10000000)?3:4;
        const auto top=image+(swapped ? 1280*768 : 0);
        // Keep one native-resolution frame for a visual check of the trees.
        if(first==1280 && f==1292 && scale==4) {
            FILE *full=fopen("yard.rgba","wb");
            if(!full || fwrite(top,sizeof(uint32_t),1280*768,full)!=1280*768 || fclose(full)) return 11;
        }
        for(int y=0;y<192;++y) for(int x=0;x<320;++x)
            pixels[y][x]=top[(y*scale+(scale-1)/2)*320*scale+x*scale+(scale-1)/2];
        if(fwrite(pixels,sizeof pixels,1,dst)!=1) return 9;
    }
    close(in[1]);
    int status;
    if(waitpid(child,&status,0)!=child || fclose(dst)) return 10;
    std::printf("frames=%u exit=%d\n",f,status);
    return 0;
}
