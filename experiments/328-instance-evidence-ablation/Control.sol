// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Observer {
    event Seen(address subject);
    function note(address subject) external { emit Seen(subject); }
}

contract Client {
    Observer private immutable primary;
    Observer private immutable secondary;

    constructor(Observer first, Observer second) {
        primary = first;
        secondary = second;
    }

    function direct(address subject) external { primary.note(subject); }
    function viaLocal(address subject) external { address recipient = subject; primary.note(recipient); }
    function viaHelper(address subject) external { forward(subject); }
    function forward(address recipient) internal { primary.note(recipient); }
    function own() external { primary.note(msg.sender); }
    function alternateField(address subject) external { secondary.note(subject); }
    function callerTarget(Observer destination, address subject) external { destination.note(subject); }
    function recover(address subject) external { try primary.note(subject) {} catch {} }
}
