pragma solidity ^0.8.17;

interface IAsset {
    function balanceOf(address account) external view returns (uint256);
    function transferFrom(address owner, address receiver, uint256 assets) external returns (bool);
}

contract CommunityClaim {
    mapping(address => uint256) public balanceOf;
    mapping(address => bool) public claimed;
    uint256 public remaining = 1000;

    function claim() external {
        require(!claimed[msg.sender] && remaining > 0);
        claimed[msg.sender] = true;
        remaining -= 1;
        balanceOf[msg.sender] += 1;
    }
}

contract SharePool {
    IAsset public immutable asset;
    mapping(address => uint256) public balanceOf;

    constructor(IAsset underlying) { asset = underlying; }

    function deposit(uint256 amount, address beneficiary) external {
        uint256 beforeBalance = asset.balanceOf(address(this));
        require(asset.transferFrom(msg.sender, address(this), amount));
        balanceOf[beneficiary] += asset.balanceOf(address(this)) - beforeBalance;
    }
}
