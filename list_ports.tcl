if {$argc != 3} {
    puts stderr "Usage: tclsh list_ports.tcl library-directory host port"
    exit 1
}
lassign $argv library host port
if {[catch {
    lappend auto_path $library
    package require IxTclNetwork
    set connection [ixNet connect $host -port $port -version 7.40]
    if {$connection ne "::ixNet::OK"} {
        error "IxNetwork refused the connection: $connection"
    }
    set ports [ixNet getList [ixNet getRoot] vport]
    if {[string match "::ixNet::ERROR*" $ports]} {
        error $ports
    }
    ixNet disconnect
    foreach vport $ports {
        puts "PORT $vport"
    }
    puts "PORT_LIST_OK"
} message]} {
    puts stderr "Cannot read ports from IxNetwork at ${host}:${port}. $message"
    exit 1
}
