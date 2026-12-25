/* Read only samples and JS labels from the test compositors we created. */
#include <inttypes.h>
#include <stdio.h>
#include <sysprof-capture.h>
int main(int argc, char **argv) {
    if(argc!=2)return 1;
    SysprofCaptureReader *r=sysprof_capture_reader_new(argv[1]);
    if(!r)return 2;
    SysprofCaptureFrameType type;
    while(sysprof_capture_reader_peek_type(r,&type)) {
        if(type==SYSPROF_CAPTURE_FRAME_JITMAP) {
            SysprofCaptureJitmapIter it;
            const SysprofCaptureJitmap *m=sysprof_capture_reader_read_jitmap(r);
            if(!m)return 3;
            sysprof_capture_jitmap_iter_init(&it,m);
            SysprofCaptureAddress addr;
            const char *label;
            while(sysprof_capture_jitmap_iter_next(&it,&addr,&label))
                printf("L\t%" PRIu64 "\t%s\n",addr,label);
        } else if(type==SYSPROF_CAPTURE_FRAME_SAMPLE) {
            const SysprofCaptureSample *s=sysprof_capture_reader_read_sample(r);
            if(!s)return 4;
            printf("S\t%" PRIi64,s->frame.time);
            for(unsigned k=0;k<s->n_addrs;k++)printf("\t%" PRIu64,s->addrs[k]);
            putchar('\n');
        } else if(!sysprof_capture_reader_skip(r))return 5;
    }
    sysprof_capture_reader_unref(r);
    return 0;
}
