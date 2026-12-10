# 理论与生物学基础

> 状态：研究笔记（初稿） · 读者：关心设计依据的人 · 依赖：[设计概览](overview.md)

本文整理 Anima 可参考的心理学、社会学与生物学知识。目标是为娱乐产品的角色建模提供可检查的概念来源，不是建立临床工具、认知科学新理论或人脑数字复刻。

## 如何使用这些理论

这些理论分别描述不同层面，不应拼成一个字面上的“人脑软件架构”：

| 参考框架 | 主要关注 | 对 Anima 的可能用途 | 不能据此声称 |
| --- | --- | --- | --- |
| 双过程理论 | 自动、快速加工与较审慎、需要控制的加工 | 区分快速反应与刻意思考的行为模式 | 人脑恰好只有两个系统，或主意识/非主意识会话就是脑内 System 1/2 |
| HEXACO | 个体相对稳定的人格差异 | 为行为倾向、动机和社交风格提供连续参数 | 人格分数能决定某一次具体行为，或 H 等同于道德规则 |
| 戈夫曼的戏剧理论 | 社会互动中的角色呈现、情境、观众和印象管理 | 建模同一角色面对不同对象时的表达与自我呈现 | 人有一个必然真实的“后台自我”，前台行为都是伪装 |
| 生理学与自主神经研究 | 身体调节、脑身双向信号和器官反馈 | 让身体状态随行动和时间改变，并影响主观感受和行为 | 一个脑区可直接映射到一个 agent，或呼吸能随意设定心率 |

## 双过程理论

“双过程理论”是认知和社会心理学中一组相关但不完全相同的理论。常见概括是：一类加工较快、自动、较少依赖有意识控制；另一类较慢、更审慎、需要注意或认知资源。它们可能并行、互相影响，也可能在不同任务中以不同方式协作。文献中的 System 1 / System 2 是方便讨论的概括，不是已确认的两个独立脑器官或两个固定人格模块。[1, 2]

### 对 Anima 的启发

- 让快速反应倾向和审慎判断倾向成为主意识行为中的不同模式，例如先出现情绪化反应，再进行修正。
- 不要强制每个快速反应都由一个非主意识对话生成，也不要把所有审慎推理都等同于主意识。对话模块是工程实现选择，不是双过程理论的必然实现。
- 可以让疲劳、时间压力、强烈情绪或注意资源影响角色是否进入较审慎的处理流程；这些关系需要通过产品规则和角色测试定义，不能仅凭理论名称推定。

## HEXACO 人格模型

HEXACO 是基于多语言人格描述词汇研究提出的六维人格结构。六个维度为诚实-谦逊（Honesty-Humility）、情绪性（Emotionality）、外向性（Extraversion）、宜人性（Agreeableness）、尽责性（Conscientiousness）和开放性（Openness to Experience）。跨七种语言的词汇研究报告了可识别的六因素结构；HEXACO-PI-R 则将维度进一步操作化为量表和分面。[3, 4]

H 维度常见分面包括真诚、公平、避免贪婪和谦逊。高 H 的描述倾向于较少操纵他人谋取私利、较少欺骗或占不公平便宜，并较少追求特权地位。[4]

### 对 Anima 的启发

- 将人格表示为可组合、连续的倾向参数，而不是固定行为脚本或人物标签。
- H 可以影响角色在隐瞒、分享、利用他人或遵守承诺等场景中的选择倾向，但不能单独决定“是否泄露某用户的秘密”。具体选择还应考虑角色意图、关系、情境、承诺和后果。
- 角色高 H 不等于系统层面的隐私隔离；角色低 H 可能在故事中选择泄密，而存储、访问控制和数据处理仍是独立的产品工程问题。
- 人格参数需要体现跨场景的统计倾向，同时允许情境、目标和关系导致例外。避免把模型维度直接变成确定性阈值，例如“H < 0.3 就泄露”。

## 戈夫曼戏剧理论

戈夫曼在《日常生活中的自我呈现》中用戏剧隐喻分析社会互动。情境、参与者、角色期待、表达方式和观众共同影响一个人如何呈现自己；前台/后台等概念描述的是互动区域及其观众边界，而不等同于“虚假的公开自我”与“唯一真实的私人自我”。这是社会学分析框架，不是神经机制。[5]

### 对 Anima 的启发

- 角色面对不同对象时可以选择不同表达方式，但应保留人格、经历和关系上的连续性。
- 建模时可区分互动情境、在场对象、对象之间可见的信息、角色承担的关系角色，以及角色试图维持的印象。
- 即时通讯中的私聊、群聊、公开动态和线下场景有不同观众范围，适合与手机、关系和信息可见性模型结合。
- “后台”不必然是角色对用户毫无保留的真实自我。角色可以在不同对象面前分别进行自我呈现，也可能对自己隐瞒动机。

## 生物学事实与边界

### 身体调节是分布式闭环

心率和其他内脏状态不是由一个单独脑区或一个“交感/副交感平衡值”完全决定。自主神经调节涉及脑干、下丘脑、其他中枢区域、脊髓/外周神经、器官本身及来自身体的反馈。脑干在许多心血管和呼吸反射的即时调节中具有重要作用；上位脑区会根据行为和环境调节自主神经输出。[6, 7]

因此，Anima 可以把心率、唤醒、疲劳、呼吸和情绪等实现为相互影响的角色状态，但建议由多个过程和环境事件共同更新，而不是由“脑干 agent”独自决定所有生理状态。小脑以运动协调和运动学习相关功能著称；自主神经任务的神经影像元分析也观察到部分小脑区域参与其中，但这不表示小脑是单独的心率控制器。[7] 脑干、小脑、下丘脑等名称可以作为概念启发，不能当作软件模块的解剖学对应关系。

### 呼吸与心率会耦合，但不能简单控制

呼吸周期会和心率变化发生耦合，常见现象包括呼吸性窦性心律不齐（RSA）：心率在呼吸周期内呈现波动。人体研究对正常人和心脏移植后去神经支配的心脏进行比较，说明 RSA 的生理来源不应被简化为单一的直接迷走神经命令。[8]

2026 年一项小样本研究比较了数种 10 分钟的缓慢深呼吸方式。12 人参加，其中 11 人的数据进入分析。不同呼吸条件改变了 RSA 和呼吸期内心率等测量值；其中部分条件下平均心率反而高于自然呼吸。它说明有意识呼吸能够改变心肺耦合指标，但不能支持“深呼吸必然立刻降低平均心率”或“只要深呼吸就必然恢复平静”。样本小、研究时程短，不能外推为普遍或长期效果。[9]

### 对 Anima 的启发

- 主意识可以通过深呼吸、活动或转移注意力等行为**间接影响**身体状态；世界引擎按时间、行为和当前状态更新生理变量，再把变化转成主观感受。
- 呼吸行为应有持续时间和渐进效果。系统不应把“深呼吸”实现成必定将心率瞬间降到固定值的指令。
- 身体状态和主观感受要区分：模拟心率变化不等于角色必然意识到心率变化；意识到某种感觉也不必等同于准确读取生理数值。
- “交感兴奋/副交感占优”可作为高层叙述性近似，但若用于状态模型，应明确它是游戏化抽象，不是一个生理测量值或完整的人体自主神经模型。

## 对架构的归纳

1. 双过程理论提供加工风格的区分，HEXACO 提供相对稳定的个体差异，戈夫曼提供依观众和情境变化的自我呈现视角；三个层面可以共同影响角色行为，但各自含义不能互相替代。
2. 生理状态应通过多输入、反馈和时间尺度更新。主意识可以发起调节身体的行为，但效果由身体过程和环境条件共同决定。
3. 主意识与多个并行非主意识对话是 Anima 的软件架构假设。生物学只能帮助选择状态和反馈关系，不能证明人脑中存在与这些对话一一对应的模块。
4. 这些参考用于娱乐角色设计。涉及具体行为的映射、参数范围和更新曲线都需要作为 Anima 的产品假设单独验证。

## 参考文献

1. Stanovich, K. E., & West, R. F. (2000). Individual differences in reasoning: Implications for the rationality debate? *Behavioral and Brain Sciences, 23*(5), 645–665. [PubMed](https://pubmed.ncbi.nlm.nih.gov/11301544/)
2. Evans, J. St. B. T. (2008). Dual-processing accounts of reasoning, judgment, and social cognition. *Annual Review of Psychology, 59*, 255–278. [DOI](https://doi.org/10.1146/annurev.psych.59.103006.093629)
3. Ashton, M. C., Lee, K., Perugini, M., Szarota, P., de Vries, R. E., Di Blas, L., Boies, K., & De Raad, B. (2004). A six-factor structure of personality-descriptive adjectives: Solutions from psycholexical studies in seven languages. *Journal of Personality and Social Psychology, 86*(2), 356–366. [DOI](https://doi.org/10.1037/0022-3514.86.2.356)
4. Ashton, M. C., & Lee, K. (2007). Empirical, theoretical, and practical advantages of the HEXACO model of personality structure. *Personality and Social Psychology Review, 11*(2), 150–166. [DOI](https://doi.org/10.1177/1088868306294907); official [HEXACO-PI-R scale descriptions](https://hexaco.org/scaledescriptions).
5. Goffman, E. (1959). *The Presentation of Self in Everyday Life*. Garden City, NY: Doubleday. (First published in 1956.) [Open Library record](https://openlibrary.org/books/OL6271863M/The_presentation_of_self_in_everyday_life.)
6. Coote, J. H., & Spyer, K. M. (2018). Central control of autonomic function. *Brain and Neuroscience Advances, 2*. [DOI](https://doi.org/10.1177/2398212818812012).
7. Beissner, F., Meissner, K., Bär, K.-J., & Napadow, V. (2013). The autonomic brain: An activation likelihood estimation meta-analysis for central processing of autonomic function. *Journal of Neuroscience, 33*(25), 10503–10511. [DOI](https://doi.org/10.1523/JNEUROSCI.1103-13.2013).
8. Bernardi, L., Keller, F., Sanders, M., Reddy, P. S., Griffith, B., Meno, F., & Pinsky, M. R. (1989). Respiratory sinus arrhythmia in the denervated human heart. *Journal of Applied Physiology, 67*(4), 1447–1455. [DOI](https://doi.org/10.1152/jappl.1989.67.4.1447).
9. Felton, M., Mohan, V., & Hundley, V. A. (2026). Acute cardiovascular responses to slow and deep breathing in normotensive men and women. *Experimental Physiology, 111*(5), 2494–2517. [DOI](https://doi.org/10.1113/EP093086).

相关文档：[设计概览](overview.md) · [研究文献分析](research.md) · [文档首页](README.md)
