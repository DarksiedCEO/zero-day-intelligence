
#define shmget fake_shmget
#define shmctl fake_shmctl
#define main guard_main
#include "/Users/andrelove/Documents/ChatGPT/Z Best Media V2/zero-day-intelligence/tools/owned_sysv_shm.c"
#undef main
static int stats, lookups, removals, removed;
static const char *scenario;
int fake_shmget(key_t key, size_t size, int flags) {
    if (!strcmp(scenario,"trap")) _Exit(99);
    if (key != 42 || size != 56 || flags != 0) _Exit(97);
    lookups++;
    if (!strcmp(scenario,"absent") || !strcmp(scenario,"key_missing_present")) {
        errno=ENOENT; return -1;
    }
    if (!strcmp(scenario,"lookup_invalid")) { errno=EINVAL; return -1; }
    if (!strcmp(scenario,"lookup") || (!strcmp(scenario,"lookup_drift") && lookups>1))
        return 124;
    return 123;
}
int fake_shmctl(int id, int command, struct shmid_ds *result) {
    if (!strcmp(scenario,"trap")) _Exit(99);
    if (id != 123) _Exit(96);
    if (command == IPC_RMID) {
        removals++;
        if (!strcmp(scenario,"remove_error")) { errno=EPERM; return -1; }
        if (strcmp(scenario,"still_present")) removed=1;
        return 0;
    }
    if (command != IPC_STAT) _Exit(95);
    stats++;
    if (removed) { errno=!strcmp(scenario,"post_remove_ambiguous") ? EIDRM : EINVAL; return -1; }
    if (!strcmp(scenario,"absent")) { errno=EINVAL; return -1; }
    if (!strcmp(scenario,"stat_error")) { errno=EPERM; return -1; }
    memset(result,0,sizeof(*result));
    result->shm_perm.uid=geteuid(); result->shm_perm.cuid=geteuid();
    result->shm_cpid=200; result->shm_ctime=100;
    result->shm_segsz=56; result->shm_nattch=0;
    if (!strcmp(scenario,"uid")) result->shm_perm.uid++;
    if (!strcmp(scenario,"cuid")) result->shm_perm.cuid++;
    if (!strcmp(scenario,"pid")) result->shm_cpid++;
    if (!strcmp(scenario,"ctime") || (!strcmp(scenario,"drift") && stats>1)) result->shm_ctime++;
    if (!strcmp(scenario,"size")) result->shm_segsz++;
    if (!strcmp(scenario,"attached")) result->shm_nattch=1;
    return 0;
}
int main(int argc,char **argv) {
    scenario=getenv("GUARD_TEST_SCENARIO");
    if (!scenario) return 94;
    int result=guard_main(argc,argv);
    fprintf(stderr,"{\"lookups\":%d,\"stats\":%d,\"removals\":%d}\n",lookups,stats,removals);
    return result;
}
