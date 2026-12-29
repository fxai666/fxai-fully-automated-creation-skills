#!/usr/bin/env bash
# ============================================================
#  ComfyUI 本体 + 自定义节点在线升级（远端执行体）
#  由 upgrade.py 上传到目标机执行；本地机也复用本脚本。
#  幂等：已最新报告「无需升级」，中断重跑安全。
#  环境变量：
#    UPG_CHECK=1         只检测不改
#    UPG_NO_RESTART=1    升级代码但不重启
#    UPG_SKIP_COMFY=1    跳过本体只升节点
#    UPG_COMFY_DIR=<路径>  显式指定 ComfyUI 根（缺省自动探测）
#    UPG_TOOLKIT_MIRROR=<url> fxai-toolkit 备用源（GitHub 握手失败时用）
# ============================================================
set -uo pipefail

CHECK_ONLY="${UPG_CHECK:-0}"
NO_RESTART="${UPG_NO_RESTART:-0}"
SKIP_COMFY="${UPG_SKIP_COMFY:-0}"
UPG_COMFY_DIR="${UPG_COMFY_DIR:-}"   # set -u 下必须先声明，否则 detect_comfy 引用即报 unbound
TK_MIRROR="${UPG_TOOLKIT_MIRROR:-https://www.modelscope.cn/fxai168/fxai-toolkit.git}"
REPORT="${UPG_REPORT:-/tmp/comfy_upgrade.report}"
BASE=/tmp/comfy_upgrade.before
: > "$REPORT"
say()  { echo "$*" | tee -a "$REPORT"; }
step() { echo; echo "======== $* ========" | tee -a "$REPORT"; }
ts()   { date '+%H:%M:%S'; }
log()  { echo "[$(ts)] $*" | tee -a "$REPORT"; }
err()  { echo "[$(ts)] [ERR] $*" | tee -a "$REPORT" >&2; }
# 绕过本地回环代理。注意：curl 7.81 不认 --noproxy='*'（等号形式报 unknown option），
# 必须用「--noproxy "*"」空格形式；星号仍需引号保护避免 shell glob 展开。
curl_local() { curl -s --noproxy "*" --max-time 20 "$@"; }

############################################################
# 1) 定位 ComfyUI
############################################################
detect_comfy() {
  [ -n "$UPG_COMFY_DIR" ] && [ -d "$UPG_COMFY_DIR/custom_nodes" ] && { echo "$UPG_COMFY_DIR"; return 0; }
  local c
  for c in /root/ComfyUI /workspace/ComfyUI /home/*/ComfyUI /opt/ComfyUI /data/ComfyUI; do
    [ -d "$c/custom_nodes" ] && { echo "$c"; return 0; }
  done
  c=$(find / -maxdepth 5 -type d -name custom_nodes -path '*ComfyUI*' 2>/dev/null | head -n1)
  [ -n "$c" ] && { echo "$(dirname "$c")"; return 0; }
  return 1
}
COMFY_DIR=$(detect_comfy || true)
if [ -z "$COMFY_DIR" ]; then
  err "没找到 ComfyUI（找不到 custom_nodes）；设 UPG_COMFY_DIR 再跑。未做任何改动。"
  exit 2
fi
CN_DIR="$COMFY_DIR/custom_nodes"
log "ComfyUI = $COMFY_DIR"

comfy_version() {
  tr -d " \t" < "$COMFY_DIR/comfyui_version.py" 2>/dev/null \
    | sed -n 's/^__version__=//p' | head -n1 | tr -d '"'
}
CV=$(comfy_version); log "当前版本 ${CV:-未知}"

############################################################
# 2) 升级前基线：object_info 节点数（升级后不该变少）
############################################################
node_counts() {
  curl_local http://127.0.0.1:8188/object_info 2>/dev/null \
    | python3 -c "import sys,json
try:
    d=json.load(sys.stdin); print('%d %d'%(len(d),sum(1 for k in d if k.startswith('FxAi'))))
except Exception: print('-1 -1')" 2>/dev/null || echo "-1 -1"
}
read -r BEFORE_ALL BEFORE_FXAI <<<"$(node_counts)"
echo "${BEFORE_ALL} ${BEFORE_FXAI}" > "$BASE"
log "基线节点数 总=${BEFORE_ALL} FxAi*=${BEFORE_FXAI}（-1 表示服务未启动）"

############################################################
# 3) 检测落后 + 依赖变化（只报告）
############################################################
step "检测落后情况"
check_repo() {
  local dir="$1" label="$2"
  if [ ! -d "$dir/.git" ]; then say "  [$label] 非 git 目录"; return; fi
  git -C "$dir" fetch origin --quiet 2>/dev/null || log "  [$label] fetch 失败（网络抖动，保留现状）"
  local cnt; cnt=$(git -C "$dir" rev-list --left-right --count HEAD...@{u} 2>/dev/null)
  [ -n "$cnt" ] && say "  [$label] 落后/领先：$cnt" || say "  [$label] 无法比对"
}
check_repo "$COMFY_DIR" "ComfyUI 本体"
check_repo "$CN_DIR/fxai-toolkit" "fxai-toolkit"

step "依赖变化检测（只报告，不自动 install -r）"
if [ -d "$COMFY_DIR/.git" ]; then
  git -C "$COMFY_DIR" diff HEAD..@{u} -- requirements.txt 2>/dev/null | tee -a "$REPORT" \
    | grep -E '^[+-][^+-]' || say "  未改 requirements.txt"
fi

[ "$CHECK_ONLY" = "1" ] && { step "检测完成（未改动任何东西）"; exit 0; }

############################################################
# 4) 升级本体：git pull --ff-only + 工作区脏/shallow 两个坑
############################################################
ff_pull() {
  local dir="$1" label="$2" branch="${3:-}"
  if [ -n "$(git -C "$dir" status --porcelain --untracked-files=no 2>/dev/null)" ]; then
    log "  [$label] 工作区有已跟踪文件改动，先 checkout 恢复（不动未跟踪文件）"
    git -C "$dir" checkout -- . 2>&1 | tail -n 2 | sed "s/^/    /" | tee -a "$REPORT"
  fi
  if [ -f "$dir/.git/shallow" ]; then
    log "  [$label] shallow clone，补全历史"
    git -C "$dir" fetch --unshallow origin >/dev/null 2>&1 \
      || git -C "$dir" fetch --deepen 3000 origin >/dev/null 2>&1 || true
  fi
  local out
  if [ -n "$branch" ]; then
    out=$(git -C "$dir" pull --ff-only origin "$branch" 2>&1 | tail -n 6)
  else
    out=$(git -C "$dir" pull --ff-only 2>&1 | tail -n 6)
  fi
  echo "$out" | sed "s/^/    /" | tee -a "$REPORT"
  echo "$out" | grep -qiE 'error|fatal|not possible'
}

if [ "$SKIP_COMFY" != "1" ] && [ -d "$COMFY_DIR/.git" ]; then
  step "升级 ComfyUI 本体"
  if ff_pull "$COMFY_DIR" "本体" master; then
    # GitHub gnutls/TLS 握手失败时降级 gitcode 镜像（不改 remote），再重试 GitHub 补齐镜像滞后的提交
    log "  GitHub 不可用，降级 gitcode 镜像 fetch"
    GC="https://gitcode.com/gh_mirrors/co/ComfyUI.git"
    if git -C "$COMFY_DIR" fetch "$GC" HEAD -q 2>/dev/null && \
       git -C "$COMFY_DIR" merge --ff-only FETCH_HEAD >/dev/null 2>&1; then
      log "  gitcode 镜像快进完成"
      if git -C "$COMFY_DIR" fetch origin master -q 2>/dev/null && \
         git -C "$COMFY_DIR" merge --ff-only FETCH_HEAD >/dev/null 2>&1; then
        log "  已用 GitHub 补齐镜像之后剩余提交"
      fi
      log "  本体已拉到最新（版本 $(comfy_version)）"
    else
      err "  本体 pull 失败，保留现有版本"
    fi
  else
    log "  本体已拉到最新（版本 $(comfy_version)）"
  fi
elif [ "$SKIP_COMFY" = "1" ]; then
  log "跳过本体（UPG_SKIP_COMFY=1）"
else
  log "本体非 git 仓库，跳过"
fi

############################################################
# 5) 升级 fxai-toolkit：GitHub 握手失败降级魔搭
############################################################
step "升级 fxai-toolkit"
TK="$CN_DIR/fxai-toolkit"
if [ -d "$TK/.git" ]; then
  log "  git 装 → 先 pull，失败则魔搭 fetch 后 ff-only"
  TKO=$(git -C "$TK" pull --ff-only 2>&1 | tail -n 4)
  if echo "$TKO" | grep -qiE 'error|fatal|gnutls|ssl|timed out'; then
    log "  GitHub 不可用，降级魔搭 fetch：$TK_MIRROR"
    if git -C "$TK" fetch "$TK_MIRROR" HEAD -q 2>/dev/null; then
      git -C "$TK" merge --ff-only FETCH_HEAD 2>&1 | tail -n 4 | sed "s/^/    /" | tee -a "$REPORT"
      log "  魔搭拉取完成"
    else
      err "  魔搭也失败，保留现有版本"
    fi
  else
    echo "$TKO" | sed "s/^/    /" | tee -a "$REPORT"
    log "  fxai-toolkit 已拉到最新"
  fi
else
  log "  非 git 目录，跳过（如需全新安装走 fxai-xiangongyun-deploy）"
fi

# 清 pycache：残留 pyc 会让节点看似加载实则没换代码
find "$CN_DIR" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null
log "  已清 custom_nodes 下 __pycache__"

############################################################
# 6) 重启（本地机/云端脚本不同，交由编排层决定）
############################################################
if [ "$NO_RESTART" = "1" ]; then
  step "跳过重启（新代码需重启生效）"
elif [ -f /root/xgyscripts/xgy_restart_comfy.sh ]; then
  step "重启 ComfyUI"
  bash /root/xgyscripts/xgy_restart_comfy.sh 2>&1 | tail -n 12 | sed "s/^/    /" | tee -a "$REPORT"
  sleep 25
else
  log "未找到云端重启脚本，本地机请按 fxai-standard 由人手动重启"
fi

############################################################
# 7) 验收：探活 + 节点数不减少
############################################################
step "验收"
H=$(curl_local -o /dev/null -w '%{http_code}' http://127.0.0.1:8188/fxai/health 2>/dev/null || echo 000)
S=$(curl_local -o /dev/null -w '%{http_code}' http://127.0.0.1:8188/system_stats 2>/dev/null || echo 000)
say "  /fxai/health=$H /system_stats=$S"
read -r AFTER_ALL AFTER_FXAI <<<"$(node_counts)"
say "  节点数 总=${AFTER_ALL} FxAi*=${AFTER_FXAI}（基线 ${BEFORE_ALL}/${BEFORE_FXAI}）"
FAIL=0
[ "$H" = "200" ] || { err "  health 非 200"; FAIL=1; }
[ "$S" = "200" ] || { err "  system_stats 非 200"; FAIL=1; }
if [ "$BEFORE_ALL" -gt 0 ] 2>/dev/null && [ "$AFTER_ALL" -lt "$BEFORE_ALL" ] 2>/dev/null; then
  err "  节点总数减少，检查 IMPORT FAILED"; FAIL=1
fi
if [ "$BEFORE_FXAI" -gt 0 ] 2>/dev/null && [ "$AFTER_FXAI" -lt "$BEFORE_FXAI" ] 2>/dev/null; then
  err "  FxAi* 节点减少，检查依赖"; FAIL=1
fi

# 默认图 bundle 四项健康检查（重启后开机自愈已重跑过补丁）
BUNDLE=$(find /root/miniconda3/envs -path '*/comfyui_frontend_package/static/assets/workflowStore-*.js' 2>/dev/null | head -n1)
[ -z "$BUNDLE" ] && BUNDLE=$(find "$COMFY_DIR" -path '*comfyui_frontend_package*/workflowStore-*.js' 2>/dev/null | head -n1)
if [ -n "$BUNDLE" ]; then
  BUNDLE_REPORT=$(python3 - "$BUNDLE" <<'PY'
import sys
p=sys.argv[1]
t=open(p,encoding='utf-8',errors='replace').read()
n_def=t.count('FXAI_DEFAULT_GRAPH_V1'); n_orig=t.count('FXAI_ORIG_K:')
op=t.count('/*'); cl=t.count('*/')
size=len(t.encode('utf-8'))
# 补丁应使体积 ≈ 原始 bundle + 单次图增量；两标记各 1 且注释配平是必要条件
ok = (n_def==1 and n_orig==1 and op==cl and op>0)
print('%d %d %d %d %d %s' % (size,n_def,n_orig,op,cl,'OK' if ok else 'BAD'))
PY
)
  read -r B_SIZE B_DEF B_ORIG B_OP B_CL B_OK <<<"$BUNDLE_REPORT"
  say "  bundle: ${B_SIZE}B 标记DEF=${B_DEF}/ORIG=${B_ORIG} 注释=${B_OP}/${B_CL} -> ${B_OK}"
  [ "$B_OK" = "OK" ] || { err "  bundle 标记/注释异常（叠加或未打补丁），force-reinstall 前端包后重打"; FAIL=1; }
  # 体积判据：标记各1+配平仍可能叠加（语法合法），用体积兜底
  # 1.61.17 健康 65747B；1.62.3 健康 92214B（原始 + 单次图增量）。叠加会明显超过 120KB
  if [ "$B_SIZE" -gt 120000 ] 2>/dev/null; then
    err "  bundle 体积 ${B_SIZE}B 异常偏大（疑似补丁叠加），拉回本地 node --check + 核对体积"; FAIL=1
  fi
else
  log "  未找到 workflowStore bundle，跳过 bundle 检查（本机可能无默认图补丁机制）"
fi

# 残留清理（升级临时文件 + 重复蓝图，只删 md5 与正式件相同的重复副本）
rm -f /tmp/xgy_upgrade.sh /tmp/xgy_upgrade.report /tmp/xgy_upgrade.before \
      /tmp/comfy_upgrade.report /tmp/comfy_upgrade.before
if [ -d "$COMFY_DIR/blueprints" ]; then
  cd "$COMFY_DIR/blueprints" || true
  for dup in "First _ Last Frame to Video (LTX-2.5).json" \
             "First _ Last Frame to Video (LTX-2.5)_1.json"; do
    if [ -f "$dup" ] && [ -f "First & Last Frame to Video (LTX-2.5).json" ]; then
      a=$(md5sum "$dup" | awk '{print $1}')
      b=$(md5sum "First & Last Frame to Video (LTX-2.5).json" | awk '{print $1}')
      [ "$a" = "$b" ] && rm -f "$dup" && log "  清重复蓝图 $dup"
    fi
  done
fi

if [ "$FAIL" = "0" ]; then step "升级完成且验收通过"; else step "有 FAIL 项，见上面 [ERR]"; fi
exit "$FAIL"
