from pathlib import Path
import os,sys

workspace, runner, lab = (Path(value).resolve() for value in sys.argv[1:4])
source = runner.read_text(encoding="utf-8")
source = source.replace('Path("C:/Users/jpamb/AppData/Local/Temp/p5target30/source")', "local_source")
source = source.replace('sys.path.append("C:/Users/jpamb/AppData/Roaming/Python/Python313/site-packages")', '')
os.chdir(lab)
sys.argv=[str(lab/"observe-target.py"),"target-tests"]
exec(compile(source,sys.argv[0],"exec"),{"local_source":workspace,"__file__":sys.argv[0],"__name__":"__main__"})
