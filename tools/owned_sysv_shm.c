/* Exact owned PostgreSQL shim cleanup. No discovery, IPC creation or PID signals.
 * The caller must bind inputs to its retained, reaped Popen and owned PIDfile.
 * A malicious same-UID compare/remove race is outside this trusted-host guard.
 */
#include <sys/types.h>
#include <sys/ipc.h>
#include <sys/shm.h>
#include <unistd.h>
#include <errno.h>
#include <inttypes.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

_Static_assert(sizeof(key_t) <= sizeof(int), "key_t must fit a checked positive int");
_Static_assert(sizeof(pid_t) <= sizeof(int), "pid_t must fit a checked positive int");
_Static_assert(sizeof(time_t) >= sizeof(int64_t), "64-bit time_t required");

enum { ARGUMENT_ERROR = 64, IDENTITY_DENIED = 65, ABSENT = 66,
       KERNEL_ERROR = 70, OUTPUT_ERROR = 74 };

struct expected {
    int id;
    key_t key;
    pid_t pid;
    time_t start;
};

static int
number(const char *text, uintmax_t minimum, uintmax_t maximum, uintmax_t *out)
{
    size_t length = 0;
    char *end = NULL;
    while (length <= 20 && text[length] != '\0') {
        if (text[length] < '0' || text[length] > '9') return 0;
        length++;
    }
    if (length == 0 || length > 20 || (length > 1 && text[0] == '0')) return 0;
    errno = 0;
    uintmax_t value = strtoumax(text, &end, 10);
    if (errno != 0 || *end != '\0' || value < minimum || value > maximum) return 0;
    *out = value;
    return 1;
}

static int
result(int code, const char *state, const char *reason, const char *operation,
       const struct expected *expected, const struct shmid_ds *snapshot, int error)
{
    int written = printf(
        "{\"version\":1,\"state\":\"%s\",\"reason\":\"%s\","
        "\"operation\":\"%s\",\"id\":%d,\"key\":%jd,\"pid\":%jd,"
        "\"start\":%jd,\"errno\":%d,\"snapshot\":",
        state, reason, operation, expected->id, (intmax_t) expected->key,
        (intmax_t) expected->pid, (intmax_t) expected->start, error);
    if (written < 0) return OUTPUT_ERROR;
    if (snapshot != NULL) {
        written = printf(
            "{\"uid\":%ju,\"cuid\":%ju,\"creator_pid\":%jd,"
            "\"ctime\":%jd,\"size\":%ju,\"nattch\":%ju}",
            (uintmax_t) snapshot->shm_perm.uid, (uintmax_t) snapshot->shm_perm.cuid,
            (intmax_t) snapshot->shm_cpid, (intmax_t) snapshot->shm_ctime,
            (uintmax_t) snapshot->shm_segsz, (uintmax_t) snapshot->shm_nattch);
    } else {
        written = printf("null");
    }
    if (written < 0 || printf("}\n") < 0 || fflush(stdout) != 0) return OUTPUT_ERROR;
    return code;
}

static const char *
identity(const struct expected *expected, const struct shmid_ds *snapshot)
{
    if (snapshot->shm_perm.uid != geteuid()) return "owner_uid_mismatch";
    if (snapshot->shm_perm.cuid != geteuid()) return "creator_uid_mismatch";
    if (snapshot->shm_cpid != expected->pid) return "creator_pid_mismatch";
    if (snapshot->shm_ctime != expected->start) return "ctime_mismatch";
    if (snapshot->shm_segsz != 56) return "segment_size_mismatch";
    if (snapshot->shm_nattch != 0) return "segment_still_attached";
    return NULL;
}

static int
missing(int error)
{
    /* EIDRM can mean deletion pending with live attachments. Be conservative. */
    return error == EINVAL;
}

int
main(int argc, char **argv)
{
    struct expected expected = {0, 0, 0, 0};
    struct shmid_ds snapshot;
    const char *operation = "none";
    uintmax_t id, key, pid, start;
    int remove_segment = 0;
    if (argc != 6 ||
        (strcmp(argv[1], "--check") != 0 && strcmp(argv[1], "--remove") != 0) ||
        !number(argv[2], 0, INT_MAX, &id) ||
        !number(argv[3], 1, INT_MAX, &key) ||
        !number(argv[4], 2, INT_MAX, &pid) ||
        !number(argv[5], 1, INT64_MAX, &start)) {
        return result(ARGUMENT_ERROR, "INVALID_ARGUMENT", "closed_numeric_arguments_required",
                      operation, &expected, NULL, 0);
    }
    expected.id = (int) id;
    expected.key = (key_t) key;
    expected.pid = (pid_t) pid;
    expected.start = (time_t) start;
    /* IPC_PRIVATE creates even with flags=0. Reject before ANY IPC syscall. */
    if (expected.key == IPC_PRIVATE || (uintmax_t) expected.start != start) {
        return result(ARGUMENT_ERROR, "INVALID_ARGUMENT", "private_or_unrepresentable_identity",
                      operation, &expected, NULL, 0);
    }
    remove_segment = strcmp(argv[1], "--remove") == 0;
    operation = remove_segment ? "remove" : "check";
    if (getuid() != geteuid() || getgid() != getegid()) {
        return result(IDENTITY_DENIED, "DENIED", "set_id_execution_forbidden",
                      operation, &expected, NULL, 0);
    }
    /* Two finite lookup/stat checks. Never IPC_CREAT, attach, or search by UID. */
    for (int pass = 0; pass < 2; pass++) {
        int found = shmget(expected.key, 56, 0);
        if (found < 0) {
            int error = errno;
            /* EINVAL here can mean an existing smaller foreign segment. */
            if (error == ENOENT) {
                /* A removed key need not imply that the exact ID is gone. */
                if (shmctl(expected.id, IPC_STAT, &snapshot) == 0) {
                    return result(IDENTITY_DENIED, "DENIED", "key_missing_id_still_present",
                                  operation, &expected, &snapshot, 0);
                }
                int stat_error = errno;
                return result(missing(stat_error) ? ABSENT : KERNEL_ERROR,
                              missing(stat_error) ? "ABSENT" : "ERROR", "missing_key_id_check",
                              operation, &expected, NULL, stat_error);
            }
            return result(KERNEL_ERROR, "ERROR", "lookup_failed",
                          operation, &expected, NULL, error);
        }
        if (found != expected.id) {
            return result(IDENTITY_DENIED, "DENIED", "key_id_mismatch",
                          operation, &expected, NULL, 0);
        }
        if (shmctl(expected.id, IPC_STAT, &snapshot) < 0) {
            int error = errno;
            return result(missing(error) ? ABSENT : KERNEL_ERROR,
                          missing(error) ? "ABSENT" : "ERROR", "stat_failed",
                          operation, &expected, NULL, error);
        }
        const char *failure = identity(&expected, &snapshot);
        if (failure != NULL) {
            return result(IDENTITY_DENIED, "DENIED", failure,
                          operation, &expected, &snapshot, 0);
        }
    }
    if (!remove_segment) {
        return result(0, "CHECKED", "exact_unattached_owned_identity",
                      operation, &expected, &snapshot, 0);
    }
    if (shmctl(expected.id, IPC_RMID, NULL) < 0) {
        int error = errno;
        return result(missing(error) ? ABSENT : KERNEL_ERROR,
                      missing(error) ? "ABSENT" : "ERROR", "remove_failed",
                      operation, &expected, &snapshot, error);
    }
    struct shmid_ds after;
    if (shmctl(expected.id, IPC_STAT, &after) == 0) {
        return result(KERNEL_ERROR, "ERROR", "removal_not_confirmed",
                      operation, &expected, &after, 0);
    }
    int error = errno;
    if (!missing(error)) {
        return result(KERNEL_ERROR, "ERROR", "removal_confirmation_failed",
                      operation, &expected, &snapshot, error);
    }
    return result(0, "REMOVED", "exact_owned_segment_absent_after_removal",
                  operation, &expected, &snapshot, 0);
}
