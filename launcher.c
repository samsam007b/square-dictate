#include <Python.h>
#include <stdlib.h>

#define SRC     "/Users/samuelbaudon/Desktop/SQWR/sqwr-dictate/src"
#define VENV    "/Users/samuelbaudon/Desktop/SQWR/sqwr-dictate/.venv/lib/python3.13/site-packages"

int main(int argc, char *argv[]) {
    setenv("PYTHONPATH", SRC ":" VENV, 1);
    char *py_args[] = { "sqwr-dictate", "-u", "-m", "sqwr_dictate", NULL };
    return Py_BytesMain(4, py_args);
}
