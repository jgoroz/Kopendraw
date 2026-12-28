/* Kopendraw · Linux ARM EABI, little endian, statically linked.
 * Read the evdev digitizer without an exclusive grab.
 * The receiver cannot supply commands or paths. */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
#define arg(x) ((int)(x))
static int sys(int n, int a, int b, int c, int d, int e) {
    register int r0 __asm__("r0") = a, r1 __asm__("r1") = b, r2 __asm__("r2") = c;
    register int r3 __asm__("r3") = d, r4 __asm__("r4") = e, r7 __asm__("r7") = n;
    __asm__ volatile ("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3),
                      "r"(r4), "r"(r7) : "memory","cc");
    return r0;
}
#define S3(n,a,b,c) sys(n,arg(a),arg(b),arg(c),0,0)
#define closefd(f) S3(6,f,0,0)
#define SEND_KEY_LEN 32
static int len(const char *p) { int i=0; while(p[i]) i++; return i; }
static int equal(const char *a, const char *b) {
    while (*a && *a==*b) {++a; ++b;} return *a==*b;
}
static void msg(const char *s) { S3(4,2,s,len(s)); }
static int all(int fd, void *p, int n, int writing) {
    char *t=p;
    while(n>0) {
        int got=S3(writing?4:3,fd,t,n);
        if (got==-4) continue;
        if (got<=0) return 0;
        n-=got; t+=got;
    }
    return 1;
}
struct waitfd { int fd; short events,revents; };
struct event {int s,us; u16 type,code; int value;};
struct wire {u16 type,code; int value;};
struct axis {int val,lo,hi,fuzz,flat,res;};
struct header {u32 magic; int x0,x1,y0,y1,pressure,flags;};
struct addr {u16 af,port; u8 ip[4],padding[8];};
_Static_assert(sizeof(struct event)==16 && sizeof(struct wire)==8 &&
               sizeof(struct header)==28 && sizeof(struct addr)==16, "ABI");
static int axis(int fd,int code,struct axis *a) {
    return S3(54,fd,0x80184540u+code,a)>=0 && a->hi>a->lo;
}
static int describe(int fd,struct header *h) {
    struct axis x,y,p,tool;
    int mt=axis(fd,53,&x) && axis(fd,54,&y);
    if (!mt && !(axis(fd,0,&x) && axis(fd,1,&y))) return 0;
    h->x0=x.lo; h->x1=x.hi; h->y0=y.lo; h->y1=y.hi;
    h->flags=mt;
    if (axis(fd,mt?58:24,&p)) {h->flags|=2;h->pressure=p.hi;}
    if (mt && axis(fd,55,&tool)) h->flags|=4;
    return 1;
}
static int permitted(int type,int code) {
    if(type==0) return code==0 || code==3; /* SYN_REPORT, SYN_DROPPED */
    if(type==1) return code==320 || code==321 || (code>=330 && code<=332);
    if(type==3) return code==0 || code==1 || code==24 || code==25 ||
        code==47 || (code>=53 && code<=55) || (code>=57 && code<=59);
    return 0;
}
static int stopping(void) {return S3(33,"/tmp/tintakobo/stop",0,0)==0;}
static int now(void) {
    int t[2]={0,0};
    S3(263,1,t,0); /* clock_gettime(CLOCK_MONOTONIC) */
    return t[0];
}
/* Forward only pen and contact events, without timestamps or keyboard input. */
static int stream(int src,int dst,struct header *h,int test) {
    struct event in[64]; struct wire out[64],beat={65535,0,0};
    struct waitfd fds[2]={{src,1,0},{dst,1,0}};
    int last=now();
    if (!all(dst,h,sizeof *h,1)) return 4;
    msg("Streaming. Open a basic notebook.\n");
    for(;;) {
        if (!test && (stopping() || now()-last>=1200)) return 0;
        int n=S3(168,fds,test?1:2,500); /* poll */
        if(n==-4) continue;
        if(n<0 || (!test && fds[1].revents)) return 0;
        if(n==0) {
            if(!test && !all(dst,&beat,sizeof beat,1)) return 0;
            continue;
        }
        if(!(fds[0].revents&1)) return 0;
        int bytes=S3(3,src,in,sizeof in);
        if(!bytes) return 0;
        if(bytes<0 || bytes%16) return 5;
        int count=0;
        for(int i=0;i<bytes/16;i++) {
            if(!permitted(in[i].type,in[i].code)) continue;
            out[count].type=in[i].type;
            out[count].code=in[i].code;
            out[count++].value=in[i].value;
            if(in[i].type==3) last=now();
        }
        if(count && !all(dst,out,count*8,1)) return 0;
    }
}
static int pair(int fd,const char *key) {
    char b[SEND_KEY_LEN]; int diff=0;
    if(!all(fd,b,sizeof b,0)) return 0;
    for(int i=0;i<SEND_KEY_LEN;i++) diff|=b[i]^key[i];
    return diff==0;
}
static int opt(int fd,int level,int name,const void *p,int n) {
    return sys(294,fd,level,name,arg(p),n);
}
static int serve(const char *dev,const char *iface,struct header *h) {
    char key[SEND_KEY_LEN];
    if(!all(0,key,sizeof key,0)) return 6;
    int s=S3(281,2,1,0),one=1; /* TCP, IPv4 */
    if(s<0 || len(iface)>15 || !*iface || opt(s,1,25,iface,len(iface)+1)<0)
        { msg("Could not bind to the USB interface.\n"); return 7; }
    opt(s,1,2,&one,4);
    /* Port 38470 (0x9646), reader address 192.168.241.2/30. */
    struct addr a={2,0x4696,{192,168,241,2},{0}};
    if(S3(282,s,&a,sizeof a)<0 || S3(284,s,1,0)<0) {
        msg("Could not bind 192.168.241.2 on USB.\n"); return 8;
    }
    msg("Waiting for the PC over USB (180 s)...\n");
    struct waitfd f={s,1,0};
    int t0=now();
    while(!stopping() && now()-t0<180) {
        int rc=S3(168,&f,1,500);
        if(rc==-4 || rc==0) continue;
        if(rc<0) return 9;
        struct addr b; int alen=sizeof b;
        int sock=S3(285,s,&b,&alen);
        if(sock<0) continue;
        int tv[2]={2,0};
        opt(sock,6,1,&one,4); /* TCP_NODELAY */
        if(b.ip[0]!=192 || b.ip[1]!=168 || b.ip[2]!=241 || b.ip[3]!=1 ||
           opt(sock,1,20,tv,sizeof tv)<0 || opt(sock,1,21,tv,sizeof tv)<0 || !pair(sock,key)) {
            msg("USB pairing failed.\n"); closefd(sock); continue;
        }
        closefd(s);
        int ev=S3(5,dev,0,0);
        if(ev<0 || !describe(ev,h)) {msg("Could not open the digitizer.\n");return 10;}
        return stream(ev,sock,h,0);
    }
    return 0;
}
__attribute__((used)) int run(int argc,char **argv) {
    struct header h={0x314b5454,0,1872,0,1404,4095,7}; /* TTK1 */
    if(argc==2 && equal(argv[1],"--test")) return stream(0,1,&h,1);
    /* Local pipe test without network or device access. */
    if(argc==2 && equal(argv[1],"--test-pair")) {
        if(!pair(1,"00000000000000000000000000000000")) return 6;
        return stream(0,1,&h,1);
    }
    if(argc==3 && equal(argv[1],"--probe")) {
        int ev=S3(5,argv[2],0,0);
        return (ev<0 || !describe(ev,&h))?2:0;
    }
    if(argc==3) return serve(argv[1],argv[2],&h);
    return 1;
}
__asm__(".text\n.arm\n.global _start\n.type _start,%function\n_start:\n"
        "ldr r0,[sp]\nadd r1,sp,#4\nbl run\nmov r7,#1\nsvc #0\n");
