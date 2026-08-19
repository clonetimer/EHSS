import re
lines = open('paper.md', encoding='utf-8').read().splitlines()
def cjk(t): return len(re.findall(r'[一-鿿]', t)) + len(re.findall(r'[A-Za-z0-9]+', t))
heads=[]
for i,l in enumerate(lines):
    m=re.match(r'^(#{1,3})\s+(.*)$', l)
    if m: heads.append((i,len(m.group(1)),m.group(2).strip()))
sec={}; cur=None
for idx,(ln,lv,title) in enumerate(heads):
    end=heads[idx+1][0] if idx+1<len(heads) else len(lines)
    wc=cjk("\n".join(lines[ln+1:end]))
    if lv==2:
        cur=title.strip(); sec[cur]=wc
    elif lv==3 and cur:
        sec[cur]+=wc
total=sum(sec.values())
order=['摘要','1 引言','2 相关工作','3 EHSS 系统与故障建模','4 多阶段诊断方法','5 实验设置与结果分析','6 讨论','7 结论']
print("total(excl refs):", total)
for k in order:
    print(f"{k:>16}  {sec[k]:>5}  {100*sec[k]/total:5.1f}%")
refs=cjk("\n".join(lines[heads[-1][0]+1:]))
print(f"{'参考文献':>16}  {refs:>5}  {100*refs/total:5.1f}%")
print("grand total:", total+refs)
