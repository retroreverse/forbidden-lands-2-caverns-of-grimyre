/* Worldgroup 3.x NT compatibility wrappers for Caverns of Grimyre (CPTGRIM.DLL). */
#include "gcomm.h"
#include "majorbbs.h"
#include "grimyre.h"

#ifdef __cplusplus
extern "C" {
#endif

extern void INIT__GRIM(void);

/* Compile-time verification of packed on-disk Btrieve and table record sizes. */
typedef char check_player_size[sizeof(struct player) == 420 ? 1 : -1];
typedef char check_room_size[sizeof(struct room) == 100 ? 1 : -1];
typedef char check_item_size[sizeof(struct item) == 30 ? 1 : -1];
typedef char check_monster_size[sizeof(struct monster) == 28 ? 1 : -1];

static char btv_scratch[4096];

/* Worldgroup 3.x NT lowercase module init entry point forwarding to DOS INIT__GRIM(). */
void init__grim(void) {
    INIT__GRIM();
}

/* Open a Btrieve database through the Worldgroup 3.x NT DFA layer. */
DFAFILE *opnbtv(char *fn, int sz) {
    return dfaOpen(fn, (USHORT)sz, NULL);
}

/* Select the active DFA file handle for subsequent Btrieve calls. */
void setbtv(DFAFILE *fp) {
    dfaSetBlk(fp);
}

/* Restore the previously active DFA file handle. */
void rstbtv(void) {
    dfaRstBlk();
}

/* Insert a new fixed-length record into the active DFA file. */
void insbtv(void *buf) {
    dfaInsert(buf);
}

/* Update the current record in the active DFA file. */
void updbtv(void *buf) {
    dfaUpdate(buf);
}

/* Delete the current record from the active DFA file. */
void delbtv(void) {
    dfaDelete();
}

/* Close a DFA file handle (NULL-safe). */
void clsbtv(DFAFILE *fp) {
    if (fp != NULL) {
        dfaClose(fp);
    }
}

/* Low-level key-only query matching DOS qrybtv(key, knum, op). */
int qrybtv(void *key, int knum, int op) {
    return dfaQuery(key, (SHORT)knum, (USHORT)op);
}

/* Low-level get matching DOS getbtv(buf, key, knum, op) with NULL-safe buffer. */
void getbtv(void *buf, void *key, int knum, int op) {
    dfaGetLock(buf != NULL ? buf : (void *)btv_scratch, key, (SHORT)knum, (USHORT)op, 0);
}

/* Low-level acquire matching DOS obtbtv(buf, key, knum, op) with NULL-safe buffer. */
int obtbtv(void *buf, void *key, int knum, int op) {
    return dfaAcqLock(buf != NULL ? buf : (void *)btv_scratch, key, (SHORT)knum, (USHORT)op, 0);
}

#ifdef __cplusplus
}
#endif
