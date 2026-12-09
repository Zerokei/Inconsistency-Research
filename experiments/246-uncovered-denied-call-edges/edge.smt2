; Local question only: can the authorization equality hold in the external frame?
; In the registered #128 configuration, the sender is the calling NFT instance
; and EntropyGenerator.owner() resolves to the separate deployment signer.
(set-logic QF_UF)
(declare-sort Principal 0)
(declare-const nft Principal)
(declare-const deployer Principal)
(declare-const sender Principal)
(declare-const owner Principal)
(assert (distinct nft deployer))
(assert (= sender nft))
(assert (= owner deployer))
(check-sat)
(push 1)
(assert (= owner sender))
(check-sat)
(pop 1)
