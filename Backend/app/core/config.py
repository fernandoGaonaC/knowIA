import getpass
import os
def _set_env(key:str)->None:
    if key not in os.environ:
        os.environ[key] = getpass.getpass(f"Enter value for {key}: ")

_set_env("GEMINI_API_KEY")
