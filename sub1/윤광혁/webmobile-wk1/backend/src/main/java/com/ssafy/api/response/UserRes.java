/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  com.fasterxml.jackson.annotation.JsonProperty
 *  io.swagger.annotations.ApiModel
 *  io.swagger.annotations.ApiModelProperty
 */
package com.ssafy.api.response;

import com.fasterxml.jackson.annotation.JsonProperty;
import com.ssafy.db.entity.User;
import io.swagger.annotations.ApiModel;
import io.swagger.annotations.ApiModelProperty;

@ApiModel(value="UserResponse")
public class UserRes {
    @ApiModelProperty(name="id")
    Long id;
    @ApiModelProperty(name="department")
    String department;
    @ApiModelProperty(name="position")
    String position;
    @ApiModelProperty(name="name")
    String name;
    @JsonProperty(value="user_id")
    @ApiModelProperty(name="user_id")
    String userId;

    public static UserRes of(User user) {
        UserRes res = new UserRes();
        res.setId(user.getId());
        res.setDepartment(user.getDepartment());
        res.setPosition(user.getPosition());
        res.setName(user.getName());
        res.setUserId(user.getUserId());
        return res;
    }

    public Long getId() {
        return this.id;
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

    public void setId(Long id) {
        this.id = id;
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
    public void setUserId(String userId) {
        this.userId = userId;
    }
}

