import sys, time
sys.path.insert(0, r"C:\bot")
import yy_brain

a = yy_brain.consolidate()
b = yy_brain.make_profile()
with open(r"C:\bot\yy.log", "a", encoding="utf-8") as fh:
    fh.write("[" + time.strftime("%m-%d %H:%M:%S") + f"] 下午整理记忆：新增 {a} 条，画像 {b} 条\n")
print("consolidate:", a, "profile:", b)