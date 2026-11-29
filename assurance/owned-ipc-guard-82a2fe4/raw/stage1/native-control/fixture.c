#include <sys/types.h>
#include <sys/ipc.h>
#include <sys/shm.h>
#include <unistd.h>
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
int main(void) {
    key_t key=(key_t)(((uintmax_t)getpid()*65537u ^ (uintmax_t)time(NULL)) & INT_MAX);
    if (key==IPC_PRIVATE) key=1;
    int id=shmget(key,56,IPC_CREAT|IPC_EXCL|0600);
    if (id<0) {printf("{\"state\":\"CREATE_FAILED\",\"errno\":%d}\n",errno);return 75;}
    void *address=shmat(id,NULL,0);
    if (address==(void *)-1) {int error=errno;shmctl(id,IPC_RMID,NULL);printf("{\"state\":\"ATTACH_FAILED\",\"errno\":%d}\n",error);return 76;}
    struct shmid_ds snapshot;
    if (shmctl(id,IPC_STAT,&snapshot)<0) {shmdt(address);shmctl(id,IPC_RMID,NULL);return 77;}
    printf("{\"state\":\"CREATED_ATTACHED\",\"id\":%d,\"key\":%jd,\"pid\":%jd,\"start\":%jd,\"uid\":%ju,\"nattch\":%ju}\n",id,(intmax_t)key,(intmax_t)getpid(),(intmax_t)snapshot.shm_ctime,(uintmax_t)geteuid(),(uintmax_t)snapshot.shm_nattch);
    fflush(stdout);
    char command[4];
    while (fgets(command,sizeof(command),stdin)!=NULL) {
        if (!strcmp(command,"D\n")) {
            if (address!=NULL && shmdt(address)<0) return 78;
            address=NULL;
            if (shmctl(id,IPC_STAT,&snapshot)<0) return 79;
            printf("{\"state\":\"DETACHED\",\"nattch\":%ju}\n",(uintmax_t)snapshot.shm_nattch);fflush(stdout);
        } else if (!strcmp(command,"X\n") && address==NULL) {
            return 0; /* Deliberately leave this ONE owned object for guarded cleanup. */
        } else if (!strcmp(command,"C\n")) break;
        else return 80;
    }
    if (address!=NULL && shmdt(address)<0) return 81;
    if (shmctl(id,IPC_RMID,NULL)<0) return 82;
    printf("{\"state\":\"FIXTURE_CLEANED\"}\n");fflush(stdout);return 0;
}
