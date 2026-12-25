proc connect_ixnetwork {library host port} {
    global auto_path
    lappend auto_path $library
    package require IxTclNetwork
    set result [ixNet connect $host -port $port -version 7.40]
    if {$result ne "::ixNet::OK"} {
        error "IxNetwork refused the connection: $result"
    }
}

proc query {args} {
    set result [ixNet {*}$args]
    if {[string match "::ixNet::ERROR*" $result]} {
        error $result
    }
    return $result
}

proc emit {fields} {
    set line DATA
    foreach field $fields {
        binary scan [encoding convertto utf-8 $field] H* hex
        append line "\t" $hex
    }
    puts $line
}

proc require_ok {args} {
    set result [query {*}$args]
    if {$result ne "::ixNet::OK"} { error "[lindex $args 0] failed: $result" }
}

proc traffic_running {traffic} {
    set value [query getAttribute $traffic -isTrafficRunning]
    if {![string is boolean -strict $value]} { error "Unexpected traffic status: $value" }
    return [expr {$value ? 1 : 0}]
}

proc wait_for_traffic {traffic expected} {
    for {set attempt 0} {$attempt < 20} {incr attempt} {
        if {[traffic_running $traffic] == $expected} { return }
        after 250
    }
    error "Traffic did not reach running=$expected."
}

proc set_frame_size {traffic frame size} {
    require_ok setAttribute $frame -fixedSize $size
    require_ok commit
    require_ok exec apply $traffic
}

proc port_counters {page txName rxName} {
    set columns [query getAttribute $page -columnCaptions]
    set values [query getAttribute $page -rowValues]
    set nameIndex [lsearch -exact $columns "Port Name"]
    set txIndex [lsearch -exact $columns "Frames Tx."]
    set rxIndex [lsearch -exact $columns "Valid Frames Rx."]
    set bytesIndex [lsearch -exact $columns "Bytes Tx."]
    if {$nameIndex < 0 || $txIndex < 0 || $rxIndex < 0 || $bytesIndex < 0} {
        error "Required Port Statistics columns are unavailable."
    }
    set tx ""
    set rx ""
    set bytes ""
    foreach group $values {
        foreach row $group {
            set name [lindex $row $nameIndex]
            if {$name eq $txName} {
                set tx [lindex $row $txIndex]
                set bytes [lindex $row $bytesIndex]
            }
            if {$name eq $rxName} { set rx [lindex $row $rxIndex] }
        }
    }
    set result {}
    foreach counter [list $tx $rx $bytes] {
        set counter [string map {, ""} $counter]
        if {![regexp {^[0-9]+$} $counter]} {
            error "Port Statistics counters missing for $txName -> $rxName."
        }
        set counter [string trimleft $counter 0]
        lappend result [expr {$counter eq "" ? 0 : $counter}]
    }
    return $result
}

proc run_sweep {root duration sizes} {
    if {![string is integer -strict $duration] || $duration < 3 || $duration > 30
        || [llength $sizes] < 1 || [llength $sizes] > 10} {
        error "Expected duration of 3–30 seconds and 1–10 frame sizes."
    }
    foreach size $sizes {
        if {![string is integer -strict $size] || $size < 64 || $size > 1518} {
            error "Frame sizes must be in the range 64–1518 bytes."
        }
    }
    set traffic "$root/traffic"
    if {[traffic_running $traffic]} { error "Traffic is already running." }
    set items [query getList $traffic trafficItem]
    if {[llength $items] != 1 || ![string match "::ixNet::OBJ-*/trafficItem:*" [lindex $items 0]]} {
        error "The sweep requires exactly one Traffic Item."
    }
    set streams [query getList [lindex $items 0] highLevelStream]
    if {[llength $streams] != 1 || ![string match "::ixNet::OBJ-*/highLevelStream:*" [lindex $streams 0]]} {
        error "The sweep requires exactly one Flow Group."
    }
    set stream [lindex $streams 0]
    set txPort [query getAttribute $stream -txPortId]
    set rxPorts [query getAttribute $stream -rxPortIds]
    if {[llength $rxPorts] != 1 || $txPort eq [lindex $rxPorts 0]} {
        error "The sweep requires one distinct Tx and Rx port."
    }
    set rxPort [lindex $rxPorts 0]
    foreach port [list $txPort $rxPort] {
        if {![string match "::ixNet::OBJ-*/vport:*" $port]
            || [query getAttribute $port -state] ne "up"} {
            error "Test port is unavailable or its link is not up: $port"
        }
    }
    set txName [query getAttribute $txPort -name]
    set rxName [query getAttribute $rxPort -name]
    if {$txName eq $rxName} { error "Port names must uniquely identify the Tx and Rx rows." }

    set page ""
    foreach view [query getList "$root/statistics" view] {
        if {[query getAttribute $view -caption] eq "Port Statistics"} {
            set page "$view/page"
            break
        }
    }
    if {$page eq ""} { error "Port Statistics is unavailable." }
    port_counters $page $txName $rxName

    set frame "$stream/frameSize"
    set original [query getAttribute $frame -fixedSize]
    if {![string is integer -strict $original]} { error "Cannot read the original fixed frame size." }
    set mayBeRunning 0
    set failed [catch {
        foreach size $sizes {
            set_frame_size $traffic $frame $size
            after 1000
            lassign [port_counters $page $txName $rxName] txBefore rxBefore bytesBefore
            set mayBeRunning 1
            require_ok exec start $traffic
            wait_for_traffic $traffic 1
            after [expr {$duration * 1000}]
            require_ok exec stop $traffic
            wait_for_traffic $traffic 0
            set mayBeRunning 0
            after 2000
            lassign [port_counters $page $txName $rxName] txAfter rxAfter bytesAfter
            set tx [expr {$txAfter - $txBefore}]
            set rx [expr {$rxAfter - $rxBefore}]
            set bytes [expr {$bytesAfter - $bytesBefore}]
            if {$tx < 0 || $rx < 0 || $bytes < 0} {
                error "Port counters decreased during the trial for size $size."
            }
            emit [list $size $tx $rx $bytes]
        }
    } message]

    if {[catch {
        if {$mayBeRunning && [traffic_running $traffic]} {
            require_ok exec stop $traffic
        }
        wait_for_traffic $traffic 0
        set_frame_size $traffic $frame $original
    } cleanupError]} {
        error "Cleanup failed: $cleanupError. Check traffic and restore frame size $original. Trial result: $message"
    }
    if {$failed} { error $message }
}

proc run_query {operation args} {
    set root [string trimright [query getRoot] /]
    set viewId [lindex $args 0]
    switch -- $operation {
        load_config {
            if {[traffic_running "$root/traffic"]} {
                error "Traffic is running. Stop it before loading a configuration."
            }
            set path [encoding convertfrom utf-8 [binary format H* [lindex $args 0]]]
            set source [query readFrom $path]
            require_ok exec loadConfig $source
        }
        run_frame_size_sweep {
            run_sweep $root [lindex $args 0] [lrange $args 1 end]
        }
        list_ports - get_port_states {
            foreach port [query getList "${root}/" vport] {
                if {$operation eq "list_ports"} {
                    emit [list $port]
                } else {
                    emit [list $port [query getAttribute $port -state]]
                }
            }
        }
        list_chassis {
            foreach chassis [query getList "${root}/availableHardware" chassis] {
                emit [list $chassis [query getAttribute $chassis -state]]
            }
        }
        get_traffic_status {
            set running [query getAttribute "${root}/traffic" -isTrafficRunning]
            if {![string is boolean -strict $running]} {
                error "Unexpected traffic status: $running"
            }
            emit [list [expr {$running ? 1 : 0}]]
        }
        list_stat_views {
            foreach view [query getList "${root}/statistics" view] {
                emit [list $view]
            }
        }
        get_statistics {
            set views [query getList "${root}/statistics" view]
            if {[lsearch -exact $views $viewId] < 0} {
                set matches {}
                foreach view $views {
                    if {[query getAttribute $view -caption] eq $viewId} { lappend matches $view }
                }
                if {[llength $matches] == 0} {
                    error "Statistics view not found: $viewId. Use an ID from list_stat_views."
                }
                if {[llength $matches] > 1} {
                    error "Statistics caption is ambiguous: $viewId. Use an ID from list_stat_views."
                }
                set viewId [lindex $matches 0]
            }
            set page "$viewId/page"
            set columns [query getAttribute $page -columnCaptions]
            set values [query getAttribute $page -rowValues]
            if {$columns eq "::ixNet::OK"} { set columns {} }
            emit $columns
            if {$values ne "::ixNet::OK"} {
                foreach group $values {
                    foreach row $group { emit $row }
                }
            }
        }
        default { error "Unknown operation: $operation" }
    }
}

if {$argc < 3} {
    puts stderr "Usage: tclsh list_ports.tcl library-directory host port ?operation? ?args ...?"
    exit 1
}
lassign $argv library host port operation
if {$operation eq ""} { set operation list_ports }

set failed [catch {
    connect_ixnetwork $library $host $port
    set queryFailed [catch {run_query $operation {*}[lrange $argv 4 end]} queryError]
    catch {ixNet disconnect}
    if {$queryFailed} { error $queryError }
} message]
if {$failed} {
    puts stderr "IxNetwork $operation at ${host}:${port}: $message"
    exit 1
}
puts IXNETWORK_OK
