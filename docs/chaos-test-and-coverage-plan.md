# Azure 韧性测试场景清单（客户参考）

**最近复核：2026-12-24。** 本文说明测试什么、故障打到哪里，以及已有证据能证明什么。

| 想了解什么 | 从哪里看 |
| --- | --- |
| Portal 里有哪些场景？实际打到哪台资源、哪个实体？ | [已配置场景与目标对照表](#workspace-target-matrix) |
| 最新一轮测了多少？有哪些未测或不通过？ | [本轮结果与历史证据](#latest-retest-results) |
| 全部 70 项如何设计？哪些要用其他方式测试？ | [服务与目标索引](#scenario-target-index) |

**范围：** 70 项设计 = **20 项已配置** + **8 项有原生动作但未配置** + **42 项不能按原设计直接配置**。20 项对应 21 个自定义 Scenario（B-03 有两个变体），最新批次实跑 12 项。推荐场景不计入配置统计。

## 一、如何看“是否支持”

这里的 Chaos Studio 指**当前设计采用的 Workspaces / Scenarios，以及 AKS 扩展**，不包含旧版 Experiments（classic）。不能把某个旧版故障、任意自定义脚本或自动化 Runbook 算作当前模型的内置能力。

| 标识 | 含义 |
| --- | --- |
| **支持** | 官方已有对应故障动作；仍须满足目标区域、规格、权限及配置要求。 |
| **支持（预览）** | AKS 扩展已有对应能力，属于预览功能，不用于生产。 |
| **部分支持** | 故障注入可借用已有动作，但不能仅靠 Chaos Studio 完成该场景的时序控制或业务验证。 |
| **非原生** | 本次核对的官方动作目录及 AKS 扩展文档未列出该场景的专用内置动作，需客户端模拟、应用配合或服务自身恢复功能；不推断其他模型或未来版本也不支持。 |
| **待核验** | 有相关基础能力，但尚未确认能满足本设计的精确目标和隔离要求，不能写成已支持或永久不支持。 |

**注意：支持不等于当前环境可执行，更不等于已经测试通过。** 表中“非原生”也不表示对应 Azure 服务本身不具备恢复能力。

## 二、全部场景

<a id="scenario-target-index"></a>

下表列的是**设计目标**。计划中的目标不一定已经部署、获批或绑定；已绑定范围以[目标对照表](#workspace-target-matrix)为准。

| 服务 | 设计中的最小测试目标 |
| --- | --- |
| [虚拟机](#service-vm) | 一台测试 VM；磁盘或网络类测试还须限于专用卷或指定路径。 |
| [AKS Pod](#service-pod) | 获批命名空间内的指定工作负载和 Pod；资源压力再限定容器，网络动作作用于整个 Pod。 |
| [AKS 节点与服务网格](#service-node) | 指定 User VMSS 的明确实例；网格场景另限指定代理与控制面链路。 |
| [MySQL](#service-mysql) / [PostgreSQL](#service-postgresql) | 单个 Flexible Server；访问中断类另选真实只读副本，数据恢复使用新的隔离实例。 |
| [旧版 Redis](#service-legacy-redis) / [Managed Redis](#service-managed-redis) | 旧版缓存的指定主节点或副本；Managed Redis 的独立数据库、主实例或异地关联，按用例选择。 |
| [Blob](#service-blob) | 专用 Blob／容器；区域切换才以符合资格的测试存储账户为目标。 |
| [Service Bus](#service-servicebus) / [Event Hubs](#service-eventhubs) | 单一队列、Topic、Subscription 或 Event Hub；消费者故障另选测试消费者。 |
| [负载均衡与应用网关](#service-routing) | 测试后端池中的指定后端或探针，不用共享 AKS 负载均衡器替代。 |
| [通用客户端](#service-client) / [跨服务链路](#service-end-to-end) | 一条明确的客户端到依赖路径，或一条隔离业务链路；不以整个虚拟网络为目标。 |
| [Cosmos DB](#service-cosmos) / [RocketMQ](#service-rocketmq) | Cosmos DB 指定测试账户／区域；RocketMQ 指定 Broker VM 和该 Broker 的测试消息链路。 |

<a id="service-vm"></a>
### 1. 虚拟机：8 项

官方依据：[计算类动作目录][cs-compute]。目录列出 CPU、物理内存压力及重启等能力，未列出本表要求的网络延迟、丢包、磁盘压力和 VM 进程终止专用动作。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| V-03 | CPU 高负载，验证服务是否降级及恢复 | **支持** | 使用 CPU 压力动作；需满足代理、身份及出站要求，从低强度开始，不默认满载。 |
| V-04 | 内存高负载，验证内存不足时的行为 | **支持** | 使用物理内存压力动作；不等于持续增长的真实内存泄漏。 |
| V-05 | 指定网络路径增加延迟 | **非原生** | 当前未确认对应 Workspaces 动作，需精确网络模拟；不影响管理和恢复链路。 |
| V-06 | 指定网络路径丢包 | **非原生** | 需网络模拟工具，限定目的地址及端口；与延迟分开测试。 |
| V-07 | 测试磁盘空间或文件数耗尽 | **非原生** | 需在专用可恢复测试卷上写入有限测试文件，不能填满系统盘或业务数据盘。 |
| V-08 | 磁盘读写压力，验证吞吐下降和超时 | **非原生** | 需受控磁盘压测工具，限制速率、文件、时长和费用。 |
| V-09 | 虚拟机重启，验证服务自动恢复 | **支持** | 已有重启动作；当前配置校验通过但未执行，需先核对全部消费者及恢复方法。 |
| V-10 | 单个应用进程终止，验证进程自动拉起 | **非原生** | 当前未确认 VM 精确进程终止动作；App Service 的进程终止能力不能直接套用到 VM。 |

<a id="service-pod"></a>
### 2. AKS 容器：6 项

官方依据：[AKS 扩展能力与限制][aks-extension]。官方明确列出删除、CPU、内存、网络延迟、网络丢包五类故障，并标注为预览。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| K-01 | 删除指定 Pod，验证副本补齐和服务恢复 | **支持（预览）** | 通过 AKS 扩展执行；限定命名空间和标签，不能只看新 Pod 创建成功。 |
| K-02 | Pod CPU 高负载 | **支持（预览）** | 通过扩展施加 CPU 压力；核对容器工具、资源限制及剩余容量。 |
| K-03 | Pod 固定内存压力，观察内存不足及重启 | **支持（预览）** | 通过扩展消耗内存；固定压力不等于逐步泄漏。 |
| K-04 | Pod 网络延迟 | **支持（预览）** | 影响该 Pod 共享网络的容器，包括边车；不等于只影响一个数据库连接。 |
| K-05 | Pod 网络丢包 | **支持（预览）** | 需足够流量证明真实丢包；结束后仍须检查连通性和网络残留。 |
| K-06 | Pod 内存持续增长，模拟内存泄漏 | **非原生** | 当前扩展仅确认固定内存压力；渐进泄漏需专用测试进程或应用配合。 |

**环境复核：** 最新批次通过跳板机确认私有 AKS 已运行，测试工作负载 Ready。原场景的临时执行标签未命中任何 Pod；当前是否可以注入，见 [AKS 扩展实测记录](#45-aks-extension-应用韧性场景)。

<a id="service-node"></a>
### 3. AKS 节点与服务网格：8 项

官方依据：[计算类动作目录][cs-compute]、[AKS 节点测试指导][aks-nodes]、[网络动作目录][cs-network]。节点测试针对规模集，不能用 Pod 故障替代；精确隔离方案仍按本项目边界核验。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| N-01 | 同一可用区内的指定用户节点不可用 | **支持** | 使用节点对应的虚拟机规模集关闭动作；仅模拟这些节点丢失，不代表整个 Azure 可用区中断。 |
| N-02 | 单节点 CPU 高负载 | **支持** | 官方有规模集 CPU 压力能力；本项目精确节点选择、代理和容量条件尚未核验，不允许直接压整池。 |
| N-03 | 单节点内存高负载 | **支持** | 官方有规模集内存压力能力；当前单节点实施条件待核验，不能用 Pod 内存压力替代。 |
| N-04 | 单节点指定网络路径丢包 | **非原生** | 当前未确认对应节点级动作，需受控主机网络模拟；Pod 丢包不能替代。 |
| N-05 | 单节点指定网络路径延迟 | **非原生** | 需单节点网络模拟，保留独立恢复链路，不修改共享网络。 |
| N-06 | 单节点与 Kubernetes API Server 断连 | **待核验** | 有网络安全组规则基础动作，但精确隔离、影响范围及恢复方式未确认，当前不执行。 |
| N-07 | 仅一个用户节点不可用 | **支持** | 使用规模集关闭能力，但实际筛选必须恰好命中一个实例；当前配置校验通过、未运行，不能默认随机删除节点。 |
| I-01 | 服务网格代理与控制面断连 | **待核验** | 尚未确认等价动作、具体网格目标和隔离方法；普通 Pod 丢包不等价。 |

<a id="service-mysql"></a>
### 4. MySQL：4 项

官方依据：[数据库动作目录][cs-databases]列出 MySQL 故障转移与重启；[MySQL 备份恢复][mysql-backup]说明时间点恢复属于数据库服务自身能力。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| M-01 | 高可用主备切换 | **支持** | 已执行原生测试；需健康的高可用实例，事务和应用恢复仍需单独验证。 |
| M-02 | 数据库重启 | **支持** | 已执行原生测试；重启时长不等于应用恢复时间。 |
| M-03 | 误删或误更新后，恢复到指定时间点 | **非原生** | 使用 MySQL 时间点恢复功能，恢复到新实例，不覆盖源数据库。 |
| M-04 | 独立只读副本访问中断 | **待核验** | 需真实只读副本和精确隔离方法；高可用备用节点不能当作只读副本。 |

数据库断连、延迟、未知提交、DNS 和资源限制，另按第 11 节通用场景分别测试。

<a id="service-postgresql"></a>
### 5. PostgreSQL / PGSQL：3 项，另加 5 类通用测试

官方依据：[数据库动作目录][cs-databases]明确列出 PostgreSQL 故障转移的计划、强制两种模式；[PostgreSQL 高可用][pg-ha]及[备份恢复][pg-backup]说明主备与时间点恢复边界。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| P-01 | 计划高可用切换，验证事务和连接池恢复 | **支持** | 已执行计划切换；管理面已恢复，但事务完整性、连接池和业务恢复尚未验证。 |
| P-02 | 强制高可用切换，验证突发故障恢复 | **支持** | 原生动作支持强制模式；当前配置校验通过、尚未获执行授权，需单独评估风险。 |
| P-03 | 误删或误更新后，恢复到指定时间点 | **非原生** | 使用 PostgreSQL 时间点恢复功能，恢复到新隔离实例；核对恢复点数据及恢复耗时。 |

**PostgreSQL 还必须覆盖以下客户端测试，复用通用编号，不重复计入 70 项：**

| 通用编号 | PostgreSQL 测试内容 | Chaos Studio |
| --- | --- | --- |
| C-01.postgresql | 已有连接和新连接同时中断，验证超时、重试及连接池恢复 | **待核验**：网络阻断有基础动作，但本设计要求的单客户端、单依赖隔离尚未确认。 |
| C-02.postgresql | 数据库访问增加延迟，观察查询、提交及连接池等待 | **非原生**：需客户端路径模拟；Pod 整体延迟不等价。 |
| C-03.postgresql | 事务可能已经提交，但客户端未收到结果，验证是否重复写入 | **非原生**：需精确控制提交响应窗口，并按业务唯一编号核对。 |
| C-04.postgresql | 仅测试客户端的数据库域名解析失败，验证重新解析和重连 | **待核验**：阻断 DNS 有基础能力，但不能直接等价为单个域名、单个客户端的解析失败。 |
| C-05.postgresql | 模拟连接容量或驱动可重试错误，验证限流、排队和退避 | **非原生**：需匹配 PostgreSQL 驱动的模拟，不能用 HTTP 限流错误替代。 |

**边界说明：** 当前模块默认同可用区高可用、关闭异地冗余备份；同区切换不能证明跨可用区或跨区域容灾。当前 Workspaces 目录只确认 PostgreSQL 故障转移，不能将切换中的底层重启日志当作“普通重启测试已通过”。

<a id="service-legacy-redis"></a>
### 6. 两种 Redis：8 项

#### Azure Cache for Redis（旧产品）

官方依据：[缓存动作目录][cs-cache]、[旧版 Redis 重启说明][redis-admin]。官方明确区分主节点和副本重启及适用规格。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| R-01 | 主节点重启，验证连接切换和缓存降级 | **支持** | 已执行原生重启；缺独立节点、连接及恢复证据，不能宣称完整通过。 |
| R-02 | 副本节点重启，验证副本重新加入 | **支持** | 需有副本的规格；已执行原生动作，但副本恢复证据仍不足。 |
| R-03 | 少量热点缓存失效，验证回源和缓存击穿保护 | **非原生** | 由测试客户端使指定测试键失效，不使用全库清空替代。 |
| R-04 | 全数据库清空，验证缓存重建 | **非原生** | 当前未确认此产品的 Workspaces 清库动作；需数据面操作，仅限独占、可重建测试库。 |

<a id="service-managed-redis"></a>
#### Azure Managed Redis

官方依据：[缓存动作目录][cs-cache]列出清库和强制解除关联；[Managed Redis 异地复制说明][redis-geo]说明复制组范围及解除关联后的恢复要求。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| A-01 | 客户端无法访问缓存，验证降级和重连 | **待核验** | 对应通用断连测试；尚未确认满足集群客户端及单依赖边界的原生方案。 |
| A-02 | 清空数据库，验证回源和缓存回暖 | **支持** | 官方有清库动作；可能影响全部异地关联缓存，当前数据可重建性及删除授权未确认。 |
| A-03 | 一个区域的测试客户端不可达，切换到其他区域访问 | **非原生** | 需客户端隔离及应用端点重定向，不代表 Azure 区域中断。 |
| A-04 | 强制解除异地复制关联，验证拓扑恢复 | **支持** | 官方有解除关联动作；当前没有可操作的异地关联，暂不能执行。恢复可能需删除并重建受影响缓存，必须另行授权。 |

**两种产品不能混用动作。** 旧产品的主副本重启不能直接套到 Managed Redis；清库只允许处理可重建测试数据，不操作会话或唯一持久数据。

<a id="service-blob"></a>
### 7. Blob 存储：4 项

官方依据：[存储动作目录][cs-storage]仅列计划性故障转移；[计划切换说明][storage-planned]及[Blob 软删除恢复][blob-restore]分别说明区域切换、数据保护能力。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| S-01 | 上传、下载中断或响应丢失，验证重试及文件完整性 | **非原生** | 需客户端或传输模拟；核对内容摘要、长度、版本和重复上传。 |
| S-02 | 主访问路径异常时，切换到辅助区域只读 | **非原生** | 需存储服务的辅助只读能力及客户端切换；当前 ZRS 配置不满足条件。 |
| S-03 | 存储账户计划性区域故障转移 | **支持** | 官方有计划性切换动作；影响整个账户，当前 ZRS 不具备所需异地冗余条件。 |
| S-04 | 文件误删或覆盖后恢复 | **非原生** | 使用 Blob 软删除或版本恢复；不是 Chaos Studio 故障转移动作。 |

<a id="service-servicebus"></a>
### 8. Service Bus：5 项

官方依据：[消息动作目录][cs-messaging]列出队列、主题、订阅状态变更；[Service Bus 异地复制][sb-geo]区分数据复制与仅元数据灾备。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| B-01 | 队列禁止发送，验证生产者失败或持久排队 | **支持** | 已执行单队列状态变更，状态恢复已确认；消息及业务完整性尚未验证。 |
| B-02 | 队列禁止接收，验证消息积压和恢复消费 | **支持** | 已执行单队列状态变更；积压、重复消费及死信仍需验证。 |
| B-03 | 禁用主题或订阅，验证发布订阅影响 | **支持** | 主题和订阅分开测，已限定专用实体；原生验证要求 namespace 层写权限，结束后需显式恢复原状态。 |
| B-04 | 业务已处理但消息确认失败，或处理超过锁续期预算 | **非原生** | 需消费者时序控制，核对重投、死信及重复业务操作；普通禁收不能替代。 |
| B-05 | 跨区域数据复制切换，验证消息保留和恢复 | **非原生** | 使用 Service Bus 自身 Geo-Replication；只复制元数据的 Geo-DR 不等价。 |

<a id="service-eventhubs"></a>
### 9. Event Hubs：6 项

官方依据：[消息动作目录][cs-messaging]列出事件中心状态变更；[元数据灾备][eh-dr]明确不复制事件，[数据异地复制][eh-geo]则复制事件及相关状态。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| H-01 | 禁止发送事件，验证生产者重试和缓冲 | **支持** | 已执行单事件中心状态变更；发布确认及事件完整性尚未验证。 |
| H-02 | 禁用事件中心，验证读写恢复 | **支持** | 已执行状态变更并恢复；消费检查点及重放尚未验证。 |
| H-03 | 业务处理后、保存消费检查点前中断消费者 | **部分支持** | 可用 Pod 删除制造消费者中断，但精确时点、事件重放及去重需应用配合。 |
| H-04 | 暂停消费者，制造积压后恢复追赶 | **非原生** | 需暂停专用消费者；禁用事件中心不等于只暂停消费，需控制积压及事件保留时间。 |
| H-05 | 跨区域元数据灾备切换 | **非原生** | 使用 Event Hubs Geo-DR；不复制事件数据，旧事件去向需单独说明。 |
| H-06 | 跨区域事件数据复制切换 | **非原生** | 使用 Event Hubs Geo-Replication，核对规格、复制状态和允许数据损失；不能用 H-05 替代。 |

<a id="service-routing"></a>
### 10. 负载均衡与应用网关：6 项

以下均为后续设计，目前没有获批测试目标；不因此操作 AKS 托管的共享负载均衡资源。

官方依据：[网络动作目录][cs-network]列出网络安全组规则及 Load Balancer 后端管理状态；未列出 Application Gateway 专属故障或精确探针异常动作。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| L-01 | Load Balancer 单后端不可用，验证摘流 | **支持** | 官方支持调整后端管理状态；只能证明后端被摘流，不能等同虚拟机实际宕机。 |
| L-02 | Load Balancer 单后端网络中断 | **待核验** | 有网络安全组规则动作，但目标关联、隔离及恢复方案待确认；管理状态变更不能替代。 |
| L-03 | Load Balancer 单后端健康探针异常 | **非原生** | 需专用探针响应或应用模拟，不能只把后端管理状态改为不可用。 |
| G-01 | Application Gateway 单后端实例或进程故障 | **部分支持** | 可在合格后端使用 VM 重启或 Pod 删除；不是应用网关专属动作，路由及业务验证需补充。 |
| G-02 | Application Gateway 单后端网络中断 | **待核验** | 可评估网络安全组规则基础能力，但精确目标和不影响共享网络的方案尚未确认。 |
| G-03 | Application Gateway 单后端健康探针异常 | **非原生** | 需专用探针响应或应用模拟，验证摘流及恢复纳流。 |

<a id="service-client"></a>
### 11. 所有依赖共用的客户端测试：5 项

以下按 MySQL、PostgreSQL、两种 Redis、Blob、Service Bus、Event Hubs 的实际协议分别执行。一个产品通过不代表其他产品通过。

官方依据：[网络动作目录][cs-network]和[官方场景模板][cs-scenarios]。例如 DNS 模板通过网络安全组阻断 53 端口实现，不等于只让一个指定域名解析失败。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| C-01 | 一个测试客户端到一个依赖的连接中断 | **待核验** | 有网络安全组阻断能力，但当前要求同时覆盖新旧连接、仅影响指定客户端和依赖，等价实现未确认。 |
| C-02 | 一个依赖访问路径增加延迟 | **非原生** | 需精确路径模拟；AKS 扩展的 Pod 整体网络延迟不等价。 |
| C-03 | 请求已到服务，但调用方未收到处理结果 | **非原生** | 需协议或应用配合制造“结果未知”窗口，验证不丢数据、不重复执行业务。 |
| C-04 | 指定依赖域名解析失败 | **待核验** | 官方有 DNS 阻断相关模板及网络规则动作，但单客户端、单域名的精确范围尚未确认。 |
| C-05 | 协议限流、连接或资源限制 | **非原生** | 需匹配实际驱动及协议的错误模拟；SQL、Redis、AMQP 不能统一当成 HTTP 限流处理。 |

<a id="service-cosmos"></a>
### 12. Cosmos DB：2 项，本轮不选

官方依据：[数据库动作目录][cs-databases]列出指定区域离线，不包含应用层未知结果或限流模拟。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| D-01 | 客户端连接异常、限流或结果未知 | **非原生** | 需客户端模拟，复用通用场景；不通过降低共享吞吐制造故障。 |
| D-02 | 指定区域离线，验证多区域读写和恢复 | **支持** | 官方有区域离线动作；需合格多区域账户，单区域账户不能执行。 |

<a id="service-rocketmq"></a>
### 13. RocketMQ：2 项，本轮不选

官方依据：[计算类动作目录][cs-compute]支持的是承载 VM 的故障；[完整动作目录][cs-catalog]未列出 RocketMQ 专用动作。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| V-01 | Broker 所在虚拟机重启，验证消息持久性和恢复 | **部分支持** | VM 重启可由 Chaos Studio 完成；Broker、消息确认、重投及业务完整性需额外验证。 |
| V-02 | Broker 所在虚拟机 CPU 或内存压力 | **部分支持** | 压力注入已有原生能力；消息积压、重试和持久性不是原生动作自动判定的结果。 |

<a id="service-end-to-end"></a>
### 14. 跨服务业务链路：3 项，后续验证

官方依据：[消息动作目录][cs-messaging]、[AKS 扩展][aks-extension]提供底层故障能力；[AKS 官方测试指导][aks-nodes]要求另外测量请求和已接收数据，而非只看故障动作结果。业务编排和验收是本项目设计。

| 编号 | 测试场景 | Chaos Studio | 当前限制或其他实现方式 |
| --- | --- | --- | --- |
| E-01 | 缓存故障时，业务回源数据库并恢复缓存 | **部分支持** | 可选原生缓存故障动作；业务回源、后端容量及数据正确性需实际应用验证。 |
| E-02 | 消息发送故障时，订单先入库及发件箱，恢复后补发 | **部分支持** | 可使用 B-01 禁发动作；发件箱、最终一致性和业务去重由应用实现并验证。 |
| E-03 | 消费者 Pod 中断后重投或重放，业务不重复执行 | **部分支持** | 可使用 K-01 删除 Pod；消息确认、检查点与唯一业务结果需应用配合验证。 |

## 三、几个容易混淆的边界

- **网络中断不是一律不支持。** Chaos Studio 有网络安全组规则及 DNS 中断相关模板；但本设计要求精确到测试客户端、依赖或域名，不能直接使用影响共享网络的方案代替。
- **Pod 故障不等于节点故障，单节点故障不等于整个可用区故障。**
- **固定内存压力不等于持续增长的内存泄漏。**
- **服务状态禁用不等于真实网络故障，也不等于消费者在指定时点崩溃。**
- **故障注入可由 Chaos Studio 完成，不代表业务验收也由它完成。** 数据完整性、重试、恢复时间和消息去重仍需独立验证。
- **当前清单不自动扩展到旧版模型或其他产品。** 不把旧版 Redis、Managed Redis、Service Bus、Event Hubs 的动作和复制语义混用。

<a id="05-原生能力优先本轮执行与暂缓标注"></a>
## 四、Workspace 配置复核与实际完成情况

<a id="workspace-configuration-audit"></a>

**2026-12-24 结论：20 项已建立（21 个自定义 Scenario）。** 原 12 项的目标和排除条件已复核；新增 B-03 的两个变体、V-03/V-04 和 K-01–K-05，绑定 9 个不同 Azure 资源。B-03 两个变体通过独立 namespace 的原生校验和管理面状态验收。Workspace 另有 25 个推荐场景，不计为已建立用例。

**优先补齐的候选：** K-01 运行发现两个原副本都被替换；先查清目标解析或验证独立测试工作负载的隔离，再运行 K-02–K-05。N-07 仍须单独核对剩余容量和恢复路径。Workspace 的 target 是 Configuration 的资源筛选；一份 `approved-targets` 供 API 和 Portal 共用。

<a id="workspace-target-matrix"></a>

### 4.1 已建立：20 项

在 Portal 的 **Workspace → Scenarios** 里按下表查找名称，选择该 Scenario 的 `approved-targets`。**绑定资源**是 Azure 配置解析的对象；**受影响对象**是动作在资源内部选择的实体、节点、Pod 或容器。两者缺一不可：例如，Validate 命中 Service Bus namespace，不表示要禁用整个 namespace；命中 AKS 也不表示 Pod 选择器已命中。资源名称已脱敏，表中描述相同的行会明确注明是否共用目标。

**结果口径：** 下表统一采用 2026-12-24 13:26 起的复测。通过仅指表中标明的管理面或基础健康验收，不代表业务通过；“仅校验”表示本轮没有注入。此前结果保留在 [§4.4](#44-既有运行记录) 和 [§4.5](#45-aks-extension-应用韧性场景)。

#### 数据库、缓存与消息

| 编号 · 测试动作 | Portal Scenario | 绑定资源 → 受影响对象 | 本轮结论 |
| --- | --- | --- | --- |
| M-01 · 主备切换 | `m01-mysql-ha-failover` | MySQL Flexible Server → 高可用主备 | 管理面通过 |
| M-02 · 重启 | `m02-mysql-restart` | 同一 MySQL Flexible Server → 实例 | 管理面通过 |
| P-01 · 计划切换 | `p01-postgresql-planned-failover` | PostgreSQL Flexible Server → 高可用主备 | 原生执行失败；数据库已恢复 |
| P-02 · 强制切换 | `p02-postgresql-forced-failover` | 同一 PostgreSQL Flexible Server → 高可用主备 | 仅校验；未确认数据风险与恢复条件 |
| R-01 · 主节点重启 | `r01-legacy-redis-primary-reboot` | 旧版 Azure Cache for Redis → 主节点 | 原生成功；缺独立节点重启证据 |
| R-02 · 副本重启 | `r02-legacy-redis-secondary-reboot` | 同一旧版 Redis 缓存 → 副本 | 原生成功；缺独立节点重启证据 |
| B-01 · 禁止发送 | `b01-servicebus-send-disabled` | 原 Service Bus namespace → 单一既有队列 | 管理面通过 |
| B-02 · 禁止接收 | `b02-servicebus-receive-disabled` | 原 Service Bus namespace → 同一队列 | 管理面通过 |
| B-03 · 禁用主题／订阅 | `b03-servicebus-topic-disabled`<br>`b03-servicebus-subscription-disabled` | 独立 Service Bus 测试 namespace → 一个专用 Topic **或**其下一个 Subscription | 两变体管理面通过；分别显式恢复 `Active` |
| H-01 · 禁止发送 | `h01-eventhub-send-disabled` | Event Hubs namespace → 单一 Event Hub | 管理面通过 |
| H-02 · 禁用事件中心 | `h02-eventhub-disabled` | 同一 Event Hubs namespace → 同一 Event Hub | 管理面通过 |

#### 虚拟机与 AKS

| 编号 · 测试动作 | Portal Scenario | 绑定资源 → 受影响对象 | 本轮结论 |
| --- | --- | --- | --- |
| V-03 · CPU 压力 | `v03-vm-cpu-pressure` | 单台 RocketMQ 测试 VM → CPU（强度 10，1 分钟） | 原生成功；基础健康恢复通过 |
| V-04 · 内存压力 | `v04-vm-memory-pressure` | 同一 RocketMQ VM → 物理内存（强度 10，1 分钟） | 原生成功；基础健康恢复通过 |
| V-09 · 重启 | `v09-private-vm-restart` | 同一 RocketMQ VM → 整台 VM，不含跳板机 | 仅校验；未核实间接消费者和数据恢复 |
| N-07 · 单节点关停 | `n07-single-user-node-shutdown` | AKS User VMSS + Zone 2 → 复核时匹配 1 台实例；排除 System 池 | 仅校验；未证明失去一半 User 节点后的容量与恢复 |
| K-01 · 删除 Pod | `k01-single-http-pod-delete` | 私有 AKS → `chaos-targets` 内原 NGINX 的临时标签目标；**尚未切换到独立 Canary** | 仅校验；此前单 Pod 隔离失败 |
| K-02 · CPU 压力 | `k02-api-cpu-pressure` | 同一 AKS → `chaos-targets` 内带 `k02` 专用标签的测试 API Pod 的 `api` 容器 | 仅校验；隔离未证实 |
| K-03 · 内存压力 | `k03-api-memory-pressure` | 同一 AKS → 同一命名空间内带 `k03` 专用标签的测试 API Pod 的 `api` 容器 | 仅校验；隔离未证实 |
| K-04 · 网络延迟 | `k04-api-network-latency` | 同一 AKS → 同一命名空间内带 `k04` 专用标签的测试 API Pod 的整个网络空间 | 仅校验；隔离未证实 |
| K-05 · 网络丢包 | `k05-api-network-loss` | 同一 AKS → 同一命名空间内带 `k05` 专用标签的测试 API Pod 的整个网络空间 | 仅校验；隔离未证实 |

### 4.2 有原生动作但未建立：8 项

| 编号 | 未建立原因 | 建立前须满足 |
| --- | --- | --- |
| N-01 | User VMSS 两台实例分布于两个 zone；N-07 的单实例配置不能作为多节点或整个 zone 故障证据。缺经认证的工作负载放置和剩余容量证据。 | 核对实际实例清单、获批范围、剩余容量和恢复，不沿用单节点授权或纳入 System 池。 |
| N-02、N-03 | 区域有 VMSS 压力动作；现查 schema 只接受 `duration`、`pressureLevel`，未证明可精确选单一实例。仓库现有压力配置仅支持单独 VM。 | 先验证原生实例级选取方式和代理资格、容量及恢复，再配置；不得以整池压力替代。 |
| A-02 | Managed Redis 有一个现有数据库，但未确认数据独占且可完全重建，也未取得不可撤销清库授权。 | 选定隔离可重建数据库，核对清库影响、恢复证据和专项授权。 |
| A-04 | 上次确认没有可解除的异地关联；本次确认 Managed Redis 账户仍在，但未复查数据库的关联清单，不能据此绑定解除对象。 | 如纳入范围，需复查并明确获批异地测试拓扑、关联目标和重建恢复方案。 |
| S-03 | 现有 Storage 是 `Standard_ZRS`，无辅助区域，不能做计划性区域切换。 | 使用获批准且满足计划性切换条件的异地冗余测试账户；不为测试直接修改当前账户。 |
| L-01 | 区域有后端管理状态动作，但在当前 scope 中只查到 AKS 节点资源组的 Load Balancer，没有获批的独立测试 LB/后端。 | 选定独立测试 LB、后端池和地址；不操作 AKS 托管共享 LB。 |
| D-02 | 当前 Cosmos DB 账户只有 **1 个区域**，且原测试范围未选此场景。 | 如纳入范围，需获批多区域测试账户、明确目标区域及读写恢复检查。 |

### 4.3 不能按原场景直接建立原生配置：42 项

| 类别 | 编号 | 缺口或替代方式 |
| --- | --- | --- |
| 非原生：主机／Pod | V-05、V-06、V-07、V-08、V-10、K-06、N-04、N-05 | 缺精确路径、卷、进程或渐进泄漏动作；须在隔离测试环境用主机／应用工具，Pod 整体故障不等价。 |
| 非原生：数据恢复／异地 | M-03、P-03、S-02、S-04、B-05、H-05、H-06 | 用服务自身 PITR、软删除／版本和复制／切换能力。S-02 还缺可读辅助区域；只复制元数据不等于复制数据。 |
| 非原生：缓存、客户端和时序 | R-03、R-04、A-03、S-01、B-04、H-04、C-02、C-03、C-05、D-01 | 需专用测试客户端及协议／应用控制；旧 Redis 全库清空须用获批隔离数据面的专项测试，不能借用 Managed Redis Action。 |
| 非原生：路由探针 | L-03、G-03 | 需专用后端和可控探针异常；管理面摘流不等于探针异常。 |
| 待核验：网络隔离或缺目标 | N-06、I-01、M-04、A-01、L-02、G-02、C-01、C-04 | 尚无满足单节点、单客户端、单依赖／域名或网格控制面边界的等价动作与恢复证据。上次未发现独立 MySQL 只读副本；本次未重查副本列表，HA standby 不是只读副本。没有获批独立 LB／Gateway 后端或网格目标时不绑定共享资源。 |
| 部分支持：依赖未建立 | H-03、G-01、V-02、E-03 | 部分底层故障能力存在，但缺已核实的消费者 Pod、获批 Gateway 后端或符合资格的 Broker 压力目标；还需应用／路由层时序和恢复验收。 |
| 部分支持：可复用现有动作但未建立完整用例 | V-01、E-01、E-02 | V-01 可复用 V-09；E-01 可评估使用已绑定旧 Redis 重启动作；E-02 可复用 B-01。分别还需 Broker 持久性、缓存回源或发件箱／唯一业务效果验证，不能算独立 Scenario 已建立。 |

<a id="latest-retest-results"></a>
### 4.4 既有运行记录

**2026-12-24 新一轮复测（13:26 起，UTC+8）：** 本轮单独保存原生 Validate、Run 和目标恢复证据，不覆盖下方历史记录。20 项对应 21 个 Scenario（B-03 有两个变体）；21 个 `approved-targets` 均重新通过原生 Validate，并核对唯一目标。Pod 场景核对执行计划中的 `externalResource` 为指定私有 AKS；该结果仍不证明 Pod 选择器在集群内命中。

从跳板机完成本轮私有 AKS 预检：两个 User 节点 Ready，原 HTTP 和两跳 API 各 2/2 Ready，独立目标与对照各 1/1 Ready。当前 K-01 和 K-02–K-05 的场景执行标签均无匹配；未给任何 Pod 打上故障标签。原 K-01 仍绑定此前未通过隔离验收的场景，不把已部署的独立 Canary 当作该场景已切换。N-07 的 VMSS/zone 校验也不证明剩余容量、真实工作负载放置或恢复已满足。

本轮通过同一 Workspace 的原生 Execute 串行运行。B-01/B-02、H-01/H-02、M-01/M-02 均独立观察到管理面状态变化并确认恢复。R-01/R-02 的原生 Run / Action 均成功，Resource Health 恢复；分钟级遥测不能确认短窗口内指定节点重启，故判 **Inconclusive**。P-01 原生 Run / Action 报服务内部错误，随后真实 PostgreSQL 依次经过 `FailingOver` 和 `RecreatingStandby`，已恢复 `Ready / Healthy / Available`；本次原生执行仍为 **Failed**，未重复 Execute。数据库恢复期间，两个 PostgreSQL 场景的 Validate 会报目标状态错误，不能用批次开始时通过的校验替代实时前置检查。

数据库恢复后 P-01/P-02 都再次通过 Validate。随后，B-03 的 topic、subscription 变体各执行一次，各独立观察到 `Active → Disabled → Active`，原 namespace 的实体保持 `Active`；V-03/V-04 各执行一次，均确认原生 Action 成功、RocketMQ NameServer/Broker 监听和 Resource Health 恢复。未做消息投递、事务完整性或压力精确幅度验收。

本轮实跑 **12 项、13 个 Scenario**：12 个原生成功、1 个失败。按独立验收层级计，9 项通过管理面或基础健康验收，2 项 Inconclusive，1 项 Failed。仅 Validate、未注入的 8 项为 P-02（强制切换的数据风险与恢复许可未单独确认）、V-09（Broker 重启的间接消费者及数据恢复未核实）、N-07（单节点剩余容量和恢复条件未核实）、K-01–K-05（现有目标配置未通过独立工作负载隔离闸门）。

可复现命令与私有证据要求见[验证模块说明](../modules/chaos-validation/README.md#workspace-回归测试20-项--21-个-scenario)。

以下是 2026-11-23 已核对的运行历史；管理面影响及业务验收依据[原生测试报告](./chaos-studio-native-test-report.md)：

| 项目 | 实际情况 |
| --- | --- |
| 已执行的不同场景 | 9 项：M-01、M-02、P-01、R-01、R-02、B-01、B-02、H-01、H-02。 |
| 原生运行 | 上述 9 项各执行两轮，共 18 次，原生运行和动作均成功。 |
| 管理面影响及恢复 | 7 项有通过证据；R-01、R-02 缺独立影响和恢复证据，结论仍不确定。 |
| 尚未执行 | 其余 61 项未执行；包括尚待配置、目标不满足、未获授权、本轮不选及未来范围。 |
| 尚未证明 | 完整技术验收、真实业务可用性、事务和消息完整性、端到端恢复时间，不能从原生运行成功直接推定通过。 |

**2026-12-24 重跑：** 直接调用现有 `approved-targets` 的 Chaos Studio Validate / Execute API，不重新部署。4 项串行运行，均解析到原获批目标；Run 和 Action 均为 `Succeeded`，逐项确认实体恢复 `Active`、Resource Health 恢复 `Available` 后才进行下一项。批次结束后 Workspace 无活动运行。

| 编号 | 实际观察到的管理面状态 | Run 时长 | 管理面 |
| --- | --- | --- | --- |
| B-01 | 队列 `Active → SendDisabled → Active` | 70 秒 | Passed |
| B-02 | 队列 `Active → ReceiveDisabled → Active` | 69 秒 | Passed |
| H-01 | 事件中心 `Active → SendDisabled → Active` | 69 秒 | Passed |
| H-02 | 事件中心 `Active → Disabled → Active` | 69 秒 | Passed |

该批次证据单独保存，未覆盖 11 月记录。没有真实生产者或消费者流量及消息对账，端到端结论为 **Inconclusive**。PostgreSQL 在该批次复查时已恢复 `Ready` / `Healthy`，未触发数据库切换；VM 和 AKS 的后续测试另行记录。

**2026-12-24 后续单 VM 压力测试：** 保留 V-03 首次 `AgentInstallationError` 的记录。等待 Workspace 自动安装的 LinuxAgent 扩展达到 `Succeeded`，复核单 VM 目标、当前 Validate 和健康基线，再分别执行一次 V-03 和 V-04；未手动启动代理或调整网络。两次原生动作及事后健康检查均通过。分钟级 CPU / 可用内存指标在动作窗口有相应变化，但不能证明精确压力幅度；未验证端到端 RocketMQ 消息投递及对账，业务结论为 **Inconclusive**。

**执行原则：** 仅在明确授权的非生产目标上测试，每次一个故障；先确认范围、备份、停止条件和恢复方法。清库、强制切换、区域切换、拓扑变更另行确认风险。取消运行不等于业务恢复，本清单不构成部署或故障执行授权。

执行步骤见[部署与测试操作手册](./terraform-deployment-runbook.md#chaos-test-operations)，真实结果见[原生测试报告](./chaos-studio-native-test-report.md)，工程任务见[实施计划](./chaos-studio-implementation-plan.md)。

### 4.5 AKS Extension 应用韧性场景

使用原私有 AKS、原 Workspace 和扩展已授权的 `chaos-targets`。2026-12-24 实测 UK South `2026-11-01` Action 目录包含 5 个 Pod 动作；同区域 `2026-08-01-preview` 的目录没有这些动作，不能用此前 PaaS 场景的 API 版本推断 Pod 支持。部署成功、原生校验成功、故障真实命中和业务达标分别判定。

持续探测使用[有时限的探测 Job](../stacks/cluster/fixtures/chaos-http-continuous.yaml)，流量本身不带故障目标标签。资源和网络场景使用[双副本依赖测试 API](../stacks/cluster/fixtures/chaos-dependency-api.yaml)：API 把 NGINX 作为独立下游，每次请求最多尝试两次，用响应头记录实际尝试次数及提供响应的副本。已本地验证正常路径、一次重试、重试耗尽返回 `503`，不将本地验证等同于 AKS 故障验收。新场景经 ARM 创建，尚未导入原 Chaos Terraform state；避免用旧输入重复创建。

**K-02–K-05 共用基线 Passed：** 两跳测试已部署到现有私有 AKS。集群内 Job 的 20 次无故障请求全部成功，两个 API 副本均提供响应，下游每次一次成功。此结果不代表 CPU、内存、延迟或丢包故障已运行。

| 场景 | 隔离目标及强度 | 通过条件与恢复检查 |
| --- | --- | --- |
| K-01 | 现有双副本 NGINX。业务标签再加临时唯一标签，选择器必须恰好命中一个 Ready Pod；常规优雅删除一次，替换 Pod 不继承该标签。 | 请求在故障前、动作中、恢复后均有采样；原 UID 消失、未选中的副本保持 Ready、两个 Ready 副本在原 UID 消失后 60 秒内恢复。动作期请求成功率至少 99%，连续失败不超过 1 次；报告每 10 秒窗口的 P95。 |
| K-02 | 新增与 NGINX 独立的测试 HTTP API，具备 shell 和 `awk`；固定 2 副本，对一个容器施加 1 核、最多 60 秒。先不启用 HPA。 | 指定容器的 CPU 或限流计数发生可关联变化；未选副本不重启；压测结束后 60 秒内 P95 回到基线的 2 倍以内。验证 HPA 时另做一轮并报告扩容时间。 |
| K-03 | 同一个隔离 API 的独立运行；内存压力先取 16 MiB，容器至少留出该值加安全余量，最多 60 秒。 | 观察选中容器内存增量、OOM 和重启；未选副本不受影响，退出后恢复基线。无可信容器采样则为 Inconclusive。 |
| K-04 | 独立 HTTP 客户端 → 测试 API → 假下游服务；故障限一个 API Pod，延迟 100 ms、无抖动、最多 60 秒。 | 分别测目标与对照路径并核对超时率、P95 和下游请求量；应观测到目标路径延迟变化，且恢复后连通。 |
| K-05 | 同一条独立链路，单独运行；一个 API Pod 丢包 5%、最多 60 秒。每个探测请求只发一次，API 对下游最多重试一次。 | 记录超时和重试次数，核对下游调用量不超过原始请求数的 2 倍。无真实受影响证据不判通过。 |

K-04/K-05 先核实 Linux amd64、daemon 就绪、探针容忍时间覆盖故障窗口，以及被测 Pod 的残留网络影响恢复权限。原生状态为 `Succeeded` 后仍须实际验证连通性；若残留，仅替换已获准的目标测试 Pod，确认恢复再进入下一项。任何单次运行的目标、权限或采样不足均不扩大影响范围来凑覆盖。

**2026-12-24 K-01 云端实测：** 执行前用私网 Kubernetes API 确认选择器只匹配一个原 Pod。原生 Run 和唯一 Action 均 `Succeeded`，记录的 Action 时间跨度约 132 秒（场景参数为 60 秒，不等同于实测故障时长）。两个替代 Pod 在记录窗口内同一秒创建，两个原 UID 均消失；事后为 2/2 Ready，无临时标签。实时观察在未选副本失去 Ready 时中止，不能证明 60 秒补齐门槛。Pod events 访问被拒，AKS 当时未配置诊断日志导出，不能据此断定哪个组件执行了两次替换。

| K-01 HTTP 样本 | 成功 / 总数 | 各 10 秒窗口 P95 范围 |
| --- | ---: | ---: |
| 原生动作前的完整窗口 | 20 / 20 | 50–298 ms |
| 完全落在原生动作区间内 | 118 / 120（98.33%） | 41–68 ms |
| 原生动作后的完整窗口 | 110 / 110 | 38–74 ms |
| 整轮 | 268 / 270，连续失败 2 次 | 38–298 ms |

边界窗口仅计入整轮，不用于分阶段判定。K-01 未达到 99% 和最多一次连续失败的门槛。**不要从 Portal 重跑当前 K-01，也不要给 K-02–K-05 添加执行标签。** `Validate` 只证明解析到了预期 AKS 和 Action 参数，并不证明扩展在集群内仅操作一个 Pod。恢复执行前，先用审计或扩展证据核对控制副本变化原因，并用目标和对照分属不同 workload 的专用 fixture 验证隔离；不能用当前同 Deployment 内的临时 Pod 标签替代该验证。

后续只读核对确认：UK South `2026-11-01` Pod Delete Action 的 `AppKind` 定义为标签解析所针对的工作负载类型，默认为 `deployment`，不能用 Pod 层的一次标签查询证明作用域。相同时间段内 AKS 与节点资源组的 Azure Activity Log 没有相关管理面操作；它不是 Kubernetes 审计日志，无法归因。已为下一轮加入[只读工作负载隔离检查](../modules/chaos-validation/check_pod_target.py)：分别核对目标和对照的单副本 Deployment、Ready Pod 及其 ReplicaSet 所有权，不执行故障。

**独立 Canary 基线 Passed：** [目标／对照 fixture](../stacks/cluster/fixtures/chaos-http-canary.yaml)已部署到同一私有 AKS。两个 Ready Pod 位于不同节点，目标标签在 Deployment 和 Pod 层各匹配一个，独立 ClusterIP Service 的集群内 HTTP Job 实测 60/60 成功。原 NGINX Deployment 和 Service 未修改；这次未触发故障。

最初的临时角色以及后续自定义只读角色未能稳定读取 Events 和 ReplicaSets。改为将 Azure 内置 `Azure Kubernetes Service RBAC Reader` 仅授予跳板机托管身份、仅作用于 `chaos-targets`。跳板机实测两个 Events API 及 ReplicaSets 均返回 `200`；权限自查确认不能列出 Secret 或删除 Pod。两个 Canary 的 Pod → ReplicaSet → Deployment UID 链及不同节点均已独立核实。补查原 K-01 的两个旧 Pod，均有 `Killing` 事件，只证明容器被停止，不能识别删除请求的发起者；未重放故障。

收尾复查：Workspace 无活动运行；K-01 只有上述一次运行，K-02–K-05 各为零次。跳板机上的两条临时 namespace 写权限已撤销，保留原集群只读清点权限。

## 五、能力依据

以上链接均为微软官方文档，本次已查阅。判断方式是：**动作目录确认原生能力，扩展文档确认 Pod 能力，服务文档确认备份及异地恢复能力；项目记录说明当前是否具备条件、是否已经执行。**

2026-12-24 首轮通过 ARM 和 Azure Resource Graph 复核 Workspace、Scenario、Configuration 和区域动作目录。B-03 首次尝试采用专用 topic 级授权，无法通过 namespace 层写权限校验；后续迁到独立 namespace 才完成双变体实测。原 namespace 不扩大授权，原 Platform state 中的实体和队列保留。

[cs-catalog]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-supported-resources
[cs-compute]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-supported-resources#compute
[cs-databases]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-supported-resources#databases
[cs-cache]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-supported-resources#caching
[cs-messaging]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-supported-resources#messaging
[cs-network]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-supported-resources#networking
[cs-storage]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-workspaces-supported-resources#storage
[cs-scenarios]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-scenarios
[aks-extension]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-aks-extension-overview
[aks-nodes]: https://learn.microsoft.com/en-us/azure/chaos-studio/chaos-studio-aks-guidance
[mysql-backup]: https://learn.microsoft.com/en-us/azure/mysql/flexible-server/concepts-backup-restore
[pg-ha]: https://learn.microsoft.com/en-us/azure/postgresql/high-availability/concepts-high-availability
[pg-backup]: https://learn.microsoft.com/en-us/azure/postgresql/backup-restore/concepts-backup-restore
[redis-admin]: https://learn.microsoft.com/en-us/azure/azure-cache-for-redis/cache-administration
[redis-geo]: https://learn.microsoft.com/en-us/azure/redis/how-to-active-geo-replication
[storage-planned]: https://learn.microsoft.com/en-us/azure/storage/common/storage-failover-customer-managed-planned
[blob-restore]: https://learn.microsoft.com/en-us/azure/storage/blobs/soft-delete-blob-overview
[sb-geo]: https://learn.microsoft.com/en-us/azure/service-bus-messaging/service-bus-geo-replication
[eh-dr]: https://learn.microsoft.com/en-us/azure/event-hubs/event-hubs-geo-dr
[eh-geo]: https://learn.microsoft.com/en-us/azure/event-hubs/geo-replication
