/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.fasterxml.jackson.annotation.JsonAlias
 *  com.fasterxml.jackson.annotation.JsonProperty
 *  io.swagger.annotations.ApiModel
 *  io.swagger.annotations.ApiModelProperty
 */
package com.ssafy.api.request;

import com.fasterxml.jackson.annotation.JsonAlias;
import com.fasterxml.jackson.annotation.JsonProperty;
import io.swagger.annotations.ApiModel;
import io.swagger.annotations.ApiModelProperty;

@ApiModel(value="UserRegisterPostRequest")
public class UserRegisterPostReq {
    @ApiModelProperty(name="department", example="SSAFY")
    String department;
    @ApiModelProperty(name="position", example="\uad50\uc721\uc0dd")
    String position;
    @ApiModelProperty(name="name", example="\ud64d\uae38\ub3d9")
    String name;
    @JsonProperty(value="user_id")
    @JsonAlias(value={"id"})
    @ApiModelProperty(name="user_id", example="ssafy_web")
    String userId;
    @ApiModelProperty(name="password", example="P@ssw0rd1")
    String password;

    public String getId() {
        return this.userId;
    }

    public String getDepartment() {
        return this.department;
    }

    public String getPosition() {
        return this.position;
    }

    public String getName() {
        return this.name;
    }

    public String getUserId() {
        return this.userId;
    }

    public String getPassword() {
        return this.password;
    }

    public void setDepartment(String department) {
        this.department = department;
    }

    public void setPosition(String position) {
        this.position = position;
    }

    public void setName(String name) {
        this.name = name;
    }

    @JsonProperty(value="user_id")
    @JsonAlias(value={"id"})
    public void setUserId(String userId) {
        this.userId = userId;
    }

    public void setPassword(String password) {
        this.password = password;
    }
}

