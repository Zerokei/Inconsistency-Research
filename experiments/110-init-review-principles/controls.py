"""Synthetic contract pairs. Gold labels are kept outside model requests."""
def examples():
    setup = """contract Unit {
        uint public setting;
        bool public ready;
        address immutable trustee;
        constructor(address t) { trustee=t; }
        function configure(uint x) external { %s require(!ready); setting=x; ready=true; }
        function quote(uint n) external view returns(uint) { return n * setting; }
    }"""
    personal = """contract Directory {
        mapping(address=>uint) public preferences;
        function choose(address who,uint x) external {
            %s require(x>0 && preferences[who]==0); preferences[who]=x;
        }
        function policy(address account) external view returns(uint){return preferences[account];}
    }"""
    fixed = """contract Engine {
        bool public live; uint public step;
        function activate() external { require(!live); step=%s; live=true; }
        function next(uint x) external view returns(uint){ return x+step; }
    }"""
    wiring = """contract Registry {
        address public controller;
        constructor(address t){ %s controller=t; }
        function designate(address a) external { require(controller==address(0) && a!=address(0)); controller=a; }
        function publish() external view returns(bool){require(msg.sender==controller); return true;}
    }"""
    return [
        (setup % "", True), (setup % "require(msg.sender==trustee);", False),
        (personal % "", True), (personal % "require(who==msg.sender);", False),
        (fixed % "7", False), (fixed.replace("activate()", "activate(uint value)") % "value", True),
        (wiring % "", True), (wiring % "require(t!=address(0));", False),
    ]
