
### 数据准备

[](https://github.com/asleep-passer/AI-Powered-Network-Intrusion-Detection/blob/main/README.md#data-preparation)

`schema.py`列出了14个输入。时序、计数、大小、速率和 TCP 标志描述了流程。目标端口添加服务上下文。Init_Win_bytes_forward记录初始宣告的前向 TCP 窗口。这两个字段都接受0到65,535的整数。只有窗口接受源的标记，表示不可用的值。所有输入必须是有限的。分类器从未获得该标签。`-1`

`prepare_data.py`将 BENIGN 映射为 0，FTP-Patator 和 SSH-Patator 映射为 1。在 445,909 行输入中，有 281 行验证失败。没有一个14特征向量的二进制标签存在冲突。删除54,293个重复数据后，剩余391,335行，其中包括7,406次攻击。在预留32行演示后，脚本采样了15,000条记录，并对其进行80/20分配。种子252让分株变得可重复。分层则保持了比例接近，在12,000条训练行中发生了226次攻击，在3,000条测试行中发生了57次。 包含所有计数。`artifacts/data_summary.json`
