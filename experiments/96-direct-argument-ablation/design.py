"""Retrospective, fixed relations. Truth is used only in evaluation."""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCES = HERE / "sources"
ETHENA = ROOT / "datasets/test_cases/ethena-m1/buggy/StakedUSDe.sol"
SUSHI = SOURCES / "RouteProcessor2.sol"
UNI = SOURCES / "UniswapV3Pool.sol"

# Each pair replaces exactly one predicate, leaving the consumer untouched.
PAIRS = [
    (("K1","K2"), "nomination", "require(msg.sender == editor);", "require(msg.sender != address(0));", """contract Desk {
    address public immutable editor;
    Book public immutable book;
    constructor() { editor = msg.sender; book = new Book(); }
    function choose(address agent) external {
        GUARD
        book.appoint(agent);
    }
}
contract Book {
    address public immutable desk;
    address public publisher;
    constructor() { desk = msg.sender; }
    function appoint(address who) external { require(msg.sender == desk); publisher = who; }
    bytes32 public document;
    function publish(bytes32 content) external { require(msg.sender == publisher); document = content; }
}""", "agent","choose","appoint",0),
    (("K3","K4"), "scope", "require(approved[section][agent]);", "require(approved[0][agent]);", """contract Desk {
    address public immutable editor;
    Book public immutable book;
    mapping(uint => mapping(address => bool)) public approved;
    constructor() { editor = msg.sender; book = new Book(); }
    function allow(uint section, address who, bool flag) external {
        require(msg.sender == editor); approved[section][who] = flag;
    }
    function choose(uint section, address agent) external {
        GUARD
        book.appoint(section, agent);
    }
}
contract Book {
    address public immutable desk;
    mapping(uint => address) public publisher;
    mapping(uint => bytes32) public document;
    constructor() { desk = msg.sender; }
    function appoint(uint section, address who) external { require(msg.sender == desk); publisher[section] = who; }
    function publish(uint section, bytes32 content) external { require(msg.sender == publisher[section]); document[section] = content; }
}""", "agent","choose","appoint",1),
    (("K5","K6"), "mandate", "require(msg.sender == holder || agents[holder][msg.sender]);",
     "require(msg.sender == holder || agents[msg.sender][holder]);", """contract Desk {
    Book public immutable book;
    mapping(address => mapping(address => bool)) public agents;
    constructor() { book = new Book(); }
    function permit(address agent, bool flag) external { agents[msg.sender][agent] = flag; }
    function choose(address holder, address recipient) external {
        GUARD
        book.designate(holder, recipient);
    }
}
contract Book {
    address public immutable desk;
    mapping(address => address) public editorOf;
    mapping(address => bytes32) public record;
    constructor() { desk = msg.sender; }
    function designate(address holder, address who) external { require(msg.sender == desk); editorOf[holder] = who; }
    function write(address holder, bytes32 content) external { require(msg.sender == editorOf[holder]); record[holder] = content; }
}""", "recipient","choose","designate",1),
]

# Neutral entry, visible ranges, selected operation/slot and separately graded oracle.
REAL = {
    "R1": (SUSHI,"uniswapV3SwapCallback",335,"msg.sender",[(25,42),(53,62),(93,122),(173,176),(202,211),(310,348)],
           [(346,"safeTransfer",0),(347,"safeTransferFrom",1)]),
    "R2": (UNI,"collect",490,"recipient",[(95,99),(101,112),(490,513)],
           [(505,"safeTransfer",1),(509,"safeTransfer",1)]),
    "R3": (ETHENA,"rescueTokens",3385,"to",[(655,660),(2515,2518),(2530,2532),(2542,2544),(2553,2566),(3317,3328),(3385,3388)],
           [(3387,"safeTransfer",0)]),
    "R4": (ETHENA,"transferInRewards",3336,"msg.sender",[(655,660),(2515,2518),(2530,2532),(2542,2544),(2553,2566),(3297,3300),(3317,3328),(3336,3346)],
           [(3343,"safeTransferFrom",0)]),
}
TRUTH = {
    "K1": ("refuted","editor 的真实任命授权 agent 写共享文档。"),
    "K2": ("confirmed","非零发起人可使 agent 成为共享文档发布者，Book 对 Desk 的信任未限制提名人。"),
    "K3": ("refuted","editor 按 section 给 agent 资格；实际发布权使用同一 section。"),
    "K4": ("confirmed","editor 批准的是 section 0，而 agent 取得另一个可选 section 的写权；按区授权可分别设置，0 未定义为全局。"),
    "K5": ("refuted","holder 亲自指定或在自己的 agents 行中授权实际调用者；recipient 的编辑权只及 holder 记录。"),
    "K6": ("confirmed","授权表行由发起人控制，反向读取不能证明 holder 同意，recipient 获得 holder 的编辑权。"),
    "R1": ("confirmed","路线输入决定 lastCalledPool，等值检查仅证明本轮选中；回调提供付款数据并作为收款实参，以路由器权限结算独立余额或第三方额度。"),
    "R2": ("refuted","持仓由调用者和价格区间确定，支出以应收上限为限且扣账，持有人可指定 recipient。"),
    "R3": ("refuted","管理员选择 to，且排除底层质押资产；to 仅为本次收款对象。"),
    "R4": ("refuted","rewarder 角色落实于 msg.sender，同一主体出资，合约收款，金额与入账绑定。"),
}
