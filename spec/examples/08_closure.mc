-- A closure keeps the environment it was made in.
let k = 1 in
let addk = /x -> x + k in
let k = 1000 in
addk 41
