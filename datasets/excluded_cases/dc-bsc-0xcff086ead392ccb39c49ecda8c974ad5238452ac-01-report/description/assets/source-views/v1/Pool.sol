
pragma solidity ^0.8.6;







contract Pool {
    uint256 private s0;
    mapping(address => uint8) private s1;
    uint256 private s2;
    uint8 private s3;
    uint256 private s4;
    address private s5;


    function owner() external view returns (address) {
        return s5;
    }


    receive() external payable {}



    fallback() external {
        if (msg.sig != bytes4(0xbf699b4b)) {
            revert();
        }


        address arg0 = abi.decode(msg.data[4:], (address));
        _apply(arg0);
    }


    function _apply(address arg0) internal {
        if (_check(s5)) {
            s3 = 1;
        }

        if (s3 != 0) {
            require(msg.sender == s5);
        } else {
            require(msg.sender == s5 || s1[msg.sender] != 0);
        }



        s5 = arg0;
    }


    function _check(address account) internal view returns (bool result) {
        uint256 size;
        assembly { size := extcodesize(account) }
        result = size > 0;
    }
}
