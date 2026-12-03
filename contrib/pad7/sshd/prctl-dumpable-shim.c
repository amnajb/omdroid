/* omdroid: proot traces every process, so OpenSSH's sftp-server cannot make itself
 * undumpable and exits. This preload makes PR_SET_DUMPABLE report success for
 * sftp-server only (loaded via its wrapper); every other prctl goes to the kernel. */
#define _GNU_SOURCE
#include <stdarg.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <unistd.h>
int prctl(int option, ...) {
    va_list ap; va_start(ap, option);
    unsigned long a2 = va_arg(ap, unsigned long), a3 = va_arg(ap, unsigned long),
                  a4 = va_arg(ap, unsigned long), a5 = va_arg(ap, unsigned long);
    va_end(ap);
    if (option == PR_SET_DUMPABLE) return 0;
    return (int)syscall(SYS_prctl, option, a2, a3, a4, a5);
}
