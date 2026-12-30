# sourced by the scripts from the repository root: the tools of docs/build.md, if they are there
export PRJXRAY_DB=$PWD/tools/prjxray-db/artix7 PRJXRAY=$PWD/tools/prjxray FT710_TOOLS=$PWD/tools FT710_VENV=$PWD/tools/venv
[ ! -d oss-cad-suite ] || case ":$PATH:" in *":$PWD/oss-cad-suite/bin:"*) ;; *) export PATH=$PWD/oss-cad-suite/bin:$PATH YOSYS_CELLS=$PWD/oss-cad-suite/share/yosys/xilinx/cells_sim.v;; esac
if [ -n "$SIM" ] && [ -d tools/v5006 ]; then          # Verilator 5.006, for the simulations only: 5.055 gets this circuit wrong
  export VERILATOR_ROOT=$PWD/tools/v5006/usr/share/verilator PATH=$PWD/tools/v5006/usr/bin:$PATH
  ln -sfn ../../bin/verilator_bin "$VERILATOR_ROOT/verilator_bin"
fi
