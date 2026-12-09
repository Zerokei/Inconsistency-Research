; Manual source projections. These queries only check the authorization conditions below.
(set-logic QF_UF)
(declare-sort Address 0)
(declare-const sender Address)
(declare-const token Address)
; #11: the trusted delivery reaches the ERC1155 callback, with an admissible id.
(push)
(assert (= sender token))
(check-sat)
; Passing the early return and reaching the ERC1155 issuance site requires inequality.
(assert (distinct sender token))
(check-sat)
(pop)
; #109: a user owns the proxy, the proxy owns the vault, the user has no current proxy.
(declare-const user Address)
(declare-const proxy Address)
(declare-const zero Address)
(declare-fun registered (Address) Address)
(declare-const vaultOwner Address)
(assert (distinct user proxy zero))
(assert (= vaultOwner proxy))
(assert (= (registered user) zero))
(define-fun permit ((caller Address)) Bool
    (or (= (registered caller) vaultOwner) (= vaultOwner caller)))
(push)
(assert (permit user))
(check-sat)
(pop)
; The owner's multicall performs an ordinary CALL from proxy to action.
(push)
(assert (permit proxy))
(check-sat)
(pop)
