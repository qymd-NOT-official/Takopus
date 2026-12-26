<script setup lang="ts">
import { useDelegate } from './useDelegate'
import TrainingGuards from '../TrainingGuards.vue'
import TrainingPicker from '../TrainingPicker.vue'
import TeamStats from './TeamStats.vue'
const { plan, choices, selected, busy, held, routes, loading, recordNumbers } = useDelegate()
</script>

<template>
  <TrainingPicker v-model="choices.trainIds" :disabled="busy" />
  <div v-if="choices.trainIds.length && selected" class="suggest" aria-live="polite">
    <b>{{ loading ? '正在重排…' : plan?.details.training[0] || '暂未排出带练队伍' }}</b>
    <template v-if="choices.trainMode === 'full'">
      <small v-if="!loading && plan?.guardMenu?.growing">
        {{ plan.guardMenu.growing }} 振未满级 · {{ plan.guardMenu.retreat ? '王点前撤退' : '允许进王，留意检非违使进度' }}
      </small>
      <small v-if="!loading && plan?.guardMenu?.reason">{{ plan.guardMenu.reason }}</small>
      <small v-else>护卫和刀装够用时，优先补刀帐、补乱舞，再看练度。</small>
    </template>
    <small v-else>只带一振打 1-4，王点前撤退。临时拆队限初姿 25 级以下，护卫要有花和远战刀装。</small>
    <label>带练方式
      <select v-model="choices.trainMode" class="team" :disabled="!!choices.trainGuards">
        <option value="full">六人练级</option>
        <option value="pair" :disabled="choices.trainIds.length > 1">双人带练 · 1-4</option>
      </select>
    </label>
    <label v-if="choices.trainMode === 'full'">本次路线
      <select v-model="choices.trainRetreat" class="team">
        <option :value="null">沿用合战场设置</option>
        <option :value="true">王点前撤退</option>
        <option :value="false">允许进王</option>
      </select>
    </label>
    <label>带练部队
      <select v-model="choices.trainTeam" class="team">
        <option :value="null">自动推荐</option>
        <option v-for="n in 5" :key="n" :value="n">指定部队{{ n }}</option>
      </select>
    </label>
    <label v-if="choices.trainMode === 'full'">带练地图
      <select v-model="choices.trainChapter" class="team">
        <option :value="null">自动推荐</option>
        <option v-for="n in plan?.trainingMaps" :key="n" :value="n">指定 {{ n }}-4</option>
      </select>
    </label>
    <small v-if="choices.trainGuards">切换带练方式前，请先恢复自动选护卫。</small>
    <small v-if="choices.trainTeam || (choices.trainMode === 'full' && choices.trainChapter)">已指定的选项会保留。选回「自动推荐」即可解除。</small>
  </div>
  <label v-if="choices.trainIds.length" class="horses">
    <input v-model="choices.trainHorses" type="checkbox" :disabled="busy" /> 自动补装时给护卫配空闲快马
  </label>
  <template v-else>
  <p>用当前部队刷合战场，伤势和疲劳按合战场设置处理。</p>
  <label>部队 <select v-model="choices.team"><option v-for="n in 5" :key="n" :value="n">{{ n }}</option></select></label>
  <label>章节 <select v-model="choices.chapter"><option v-for="n in 8" :key="n" :value="n">{{ n }}</option></select></label>
  <label>地图 <select v-model="choices.map"><option v-for="n in 4" :key="n" :value="n">{{ n }}</option></select></label>
  </template>
  <details v-if="selected && routes" class="routes">
    <summary>练级与捞刀参考 · {{ routes.rows.find(r => r.fits)?.stage || '查看条件' }}</summary>
    <small>{{ routes.planned ? '试排阵容' : '上次同步' }} · 部队{{ routes.team }}最低 {{ routes.lowest }} 级，{{ routes.flowers }}/6 飘花。仅供手动参考，不改变本次委托。</small>
    <p v-if="routes.caution">{{ routes.caution }}</p>
    <TeamStats v-if="routes.stats" :stats="routes.stats" :line="routes.line" />
    <small v-else>装备资料不全或带有宝物，暂不估算部队综合能力。7-4 请核对编队页侦察，320 起中线，500 起短线。</small>
    <div v-for="r in routes.rows" :key="r.stage + r.title" class="route">
      <b>{{ r.stage }} · {{ r.title }}</b>
      <span v-if="r.xp">点均 {{ r.xp }}</span>
      <small v-if="r.manual">需手动撤退</small>
      <span v-if="r.fits">符合参考练度</span>
      <small>{{ r.reason }}</small>
      <small v-if="r.drops">{{ r.drops }}</small>
    </div>
    <details>
      <summary>多图共有掉落</summary>
      <small>六图起王点及 7-4 道中可见一期一振、莺丸、鹤丸国永、江雪左文字、萤丸。</small>
      <small>六图王点及七图起全图可见石切丸、太郎太刀、次郎太刀、蜻蛉切、御手杵。髭切、膝丸看检非违使。</small>
    </details>
    <small>点均按攻略的路线总经验除以总点数，特殊路线单独估算，未计耗时和战损。</small>
    <small>参考 <a href="https://www.taptap.cn/moment/280037516180981438" target="_blank" rel="noopener noreferrer">白月魔女的国服攻略</a>（2024）。按飘花、满合成估计，碰瓷路线另需全员中伤、满盾兵，请自行核对刀装，掉落以当期为准。未覆盖的混编、枪和薙刀不推算。</small>
  </details>
  <TrainingGuards v-if="choices.trainIds.length && selected" v-model="choices.trainGuards"
                  :menu="plan?.guardMenu" :disabled="loading || busy" />
  <details v-if="choices.trainIds.length" class="record-settings">
    <summary>游戏内部队记录 · {{ choices.trainRecords.length ? '允许使用 ' + choices.trainRecords.slice().sort().join('、') : '不使用' }}</summary>
    <div>
      <label v-for="n in recordNumbers" :key="n" class="horses">
        <input v-model="choices.trainRecords" type="checkbox" :value="n" :disabled="busy || held" /> 记录{{ n }}
      </label>
    </div>
    <small>只用空位或麻麻露保存的记录。选一个存练级队，选多个时最小编号备份原队。玩家改过的记录会跳过。取消勾选不清空游戏记录。</small>
  </details>
  <div v-if="selected && plan?.releaseOption" class="note">
    <label class="horses">
      <input v-model="choices.releaseBench" type="checkbox" :true-value="plan.releaseOption.key"
             false-value="" :disabled="busy || loading" />
      仅本次，库存不足时解除部队以外的全部刀装
    </label>
    <small>影响队外 {{ plan.releaseOption.swords }} 振，共 {{ plan.releaseOption.count }} 件，{{ plan.releaseOption.names }}。
      不动五队、马匹、御守和宝物。剩余刀装留在库存。</small>
  </div>
  <label>刷 <input v-model.number="choices.loops" type="number" min="1" max="99" /> 圈</label>
</template>

<style scoped>
.routes { margin:10px 0; border-block:1px solid #d8e3d3; padding:9px 0 }
.routes summary { cursor:pointer; font-weight:650 }
.routes small { margin:5px 0 }
.routes a { color:#205840; text-decoration:underline }
.route { margin:10px 0; padding:6px 10px; background:#f5f6ed; border-radius:8px }
.route span { color:#205840; font-size:12px; margin-left:8px }
.record-settings { flex: 1 0 100%; min-width: 0; font-size: .9em }
.record-settings summary { cursor: pointer }
.record-settings > div { display: flex; flex-wrap: wrap; gap: 6px 14px; margin-block: 8px }
.record-settings small { display: block; line-height: 1.6 }
</style>
