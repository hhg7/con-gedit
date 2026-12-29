"""Mutation test of the folding code in gedit, in the container.

usage: mutate.py <n> [<at once>]: n mutants, picked with a fixed seed from
gedit-view-fold.c and the changed lines of gedit-view.c. baseline builds come first."""
import concurrent.futures, os, random, re, subprocess, sys, shutil, json, shlex
R = "/dev/shm/gedit-fold"
SRC = R + "/src/gedit-48.1/gedit/"
B = R + "/build/gedit"
n, jobs = int(sys.argv[1]), int(sys.argv[2])
TESTS = "c keys edit copy primary drag search save python perl languages indent bottom wrap scroll tabs"
SWAPS = [("==", "!="), ("!=", "=="), ("&&", "||"), ("||", "&&"), (" < ", " <= "), (" <= ", " < "), (" > ", " >= "),
	(" + 1", ""), (" - 1", ""), ("TRUE", "FALSE"), ("FALSE", "TRUE"), ("return FALSE", "return TRUE")]

def mutants():
	out = []
	for f, only in ("gedit-view-fold.c", None), ("gedit-view.c", "_gedit_view_fold_"):
		lines = open(SRC + f).read().split("\n")
		comment = False
		body = False
		for i, l in enumerate(lines):
			if l == "{": body = True
			if l == "}": body = False
			if "/*" in l: comment = True
			skip = comment or not body or l.strip().startswith("//")
			if "*/" in l: comment = False
			if skip or (only and only not in l): continue
			code = l.split(" // ")[0]
			for a, b in SWAPS:
				if a in code: out.append((f, i, code.replace(a, b, 1), f"{a}->{b}"))
			if re.fullmatch(r"\t+[a-z_]+ \(.*\);", code): out.append((f, i, "", "deleted"))
			if re.fullmatch(r"\t+[a-z>_-]+ (=|\+=) [^;]*;", code) and "g_new0" not in code: out.append((f, i, "", "deleted"))
	return out

cc = {os.path.basename(c["file"]): c for c in json.load(open(B + "/compile_commands.json"))}
link = [l for l in subprocess.run(["ninja", "-C", B, "-t", "commands", "gedit/libgedit-48.1.so"], capture_output=True, text=True).stdout.split("\n") if "-shared" in l][-1]

def run(k, m):
	d = f"{R}/mut/{k}"
	shutil.rmtree(d, ignore_errors=True); os.makedirs(d + "/lib")
	lk = link
	if m:
		f, i, new, _ = m
		lines = open(SRC + f).read().split("\n"); lines[i] = new
		open(f"{d}/{f}", "w").write("\n".join(lines))
		c = cc[f]; args = shlex.split(c["command"])
		o = args[args.index("-o") + 1]
		args[args.index("-o") + 1] = f"{d}/m.o"; args[-1] = f"{d}/{f}"
		args = [a for a in args if a not in ("-MD",)]
		q = args.index("-MF") if "-MF" in args else None
		if q is not None: del args[q:q + 2]
		q = args.index("-MQ") if "-MQ" in args else None
		if q is not None: del args[q:q + 2]
		if subprocess.run(args + ["-I" + SRC, "-w"], cwd=B, capture_output=True).returncode: return "does not compile", ""
		lk = lk.replace(o, f"{d}/m.o")
	lk = lk.replace("-o gedit/libgedit-48.1.so", f"-o {d}/lib/libgedit-48.1.so")
	if subprocess.run(lk, shell=True, cwd=B, capture_output=True).returncode: return "does not link", ""
	env = dict(os.environ, OUTDIR=d + "/out", PRE=d + "/lib", LIMIT="40", JOBS="15")
	r = subprocess.run(["bash", R + "/t/gui.sh"] + TESTS.split(), env=env, capture_output=True, text=True).stdout
	failed = re.findall(r"FAIL (\w+)", r)
	bad = [t for t in TESTS.split() if t not in failed and "CRITICAL" in "".join(l for l in open(f"{d}/out/{t}/log") if "GTask" not in l)]
	if not failed and not bad: return "SURVIVED", ""
	shutil.rmtree(d, ignore_errors=True)
	return "killed", " ".join(failed + bad)

todo = mutants()
print(len(todo), "possible")
random.Random(int(os.environ.get("SEED", "1"))).shuffle(todo)
todo = [None] * jobs + todo[:n]
with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
	for m, (r, why) in zip(todo, ex.map(run, range(len(todo)), todo)):
		if m is None: print("baseline", r, why, flush=True)
		elif r != "killed": print(r, m[0], m[1] + 1, m[3], "|", open(SRC + m[0]).read().split("\n")[m[1]].strip(), flush=True)
		else: print("killed", m[0], m[1] + 1, m[3], "by", why, flush=True)
