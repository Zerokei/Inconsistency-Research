# ShadowFi fixed 上下文记录

本案固定源码是完整、扁平化的 ShadowFi 已验证 BSC 部署源码（1068 行），登记 SHA-256 为 `2fbf89c7a749768aa85ed2d8b35954afb5ff973c3c5c8bb2473a734a3e6d3bf2`。源码内包含 `SafeMath`、`ShadowAuth`、`DividendDistributor`、`IDEXRouter`/`IDEXFactory` 接口及 `ShadowFi`；没有 Solidity imports、继承实现未收录或需从仓库外补齐的代码依赖。因此未另行下载外部依赖源码。

登记来源为 BscScan 地址 `https://bscscan.com/address/0x91d5546564A31CE5f0f4F3302C55f6921E1916Af#code`。案例元数据记录其 Exact Match 已验证状态，并记载以 Sourcify v2 部署信息交叉核对。此复核直接检查本地 fixed 全文和哈希；未重新请求网页、未编译、未运行 EVM。

注意：本地完整代码足以判断 burn 修复及源码内权限路径，但构造函数参数、部署时 owner、当前 owner/授权配置、链上状态和部署后管理行为不由静态源码确定。管理员受信任的业务权限不按普通用户越权计入漏洞。
